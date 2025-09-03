import io
import logging
import pandas as pd
from sql_function import fetch_speed_designs
from helper import initial_transformation, handle_bangle_qty_exception, process_finding_set
from additionalworking import update_order_dataframe
from noosebuffer import splitting_mtr_into_n_and_b
from readingdescription import process_description_general
from set_processing import (
    add_rows_based_on_product,
    process_and_update_batchnos,
    determine_weight_ranges_vectorized,
    map_and_calculate_weights,
    create_remarks_for_sets
)
from edgecases import process_exceptions
from excelconverter import save_to_excel_with_sheets
import tempfile, os,re

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def run_pipeline(
    mainorder_df: pd.DataFrame,
    batchbom_df: pd.DataFrame,
    clientmaster_df: pd.DataFrame,
    gcmax_df: pd.DataFrame,
    noosebuffer_df: pd.DataFrame,
    plating_value: str,
    jo_list=None,
    file_name=None
):
    """
    Runs the minimal Titan flow on in-memory DataFrames.
    Returns (filename, bytes) for download.

    NEW: MTR split now COMBINES Noose + Buffer:
         - Singles: we write ONE sheet 'N single' containing both categories.
         - Sets:    we write ONE sheet per prefix 'Noose-set_*' containing both categories.
    """

    # --- Normalize column types and clean ---
    for col in ["Product", "ReqNo", "Description", "UOM1"]:
        if col in mainorder_df.columns:
            mainorder_df[col] = mainorder_df[col].astype(str)

    # Optional filter by JO No
    if jo_list:
        if "JO No" not in mainorder_df.columns or "JO No" not in batchbom_df.columns:
            raise ValueError("Both dataframes must contain 'JO No' to filter on JO list.")
        mainorder_df = mainorder_df[mainorder_df["JO No"].isin(jo_list)].copy()
        batchbom_df = batchbom_df[batchbom_df["JO No"].isin(jo_list)].copy()

    # Drop remarks if exists
    if "Remarks" in mainorder_df.columns:
        mainorder_df = mainorder_df.drop(columns=["Remarks"])

    # Validate Product is not null
    if mainorder_df["Product"].isnull().any():
        raise ValueError("'Product' column contains NaN values in Main Order data.")

    # Prepare clientmaster: rename columns used later
    cm = clientmaster_df.copy()
    rename_map = {
        "GrossWt": "Gross Wt",
        "SKUNo": "Client Style No",
        "BaseCollectionName": "Remark"
    }
    for old, new in rename_map.items():
        if old in cm.columns and new not in cm.columns:
            cm.rename(columns={old: new}, inplace=True)

    # Build whiteros_df subset
    missing_cols = {"Client Style No", "Remark"} - set(cm.columns)
    if missing_cols:
        raise ValueError(f"Client master missing columns: {missing_cols}")
    whiteros_df = cm[["Client Style No", "Remark"]].copy()

    # -------- Singles vs Sets split ----------
    mainorder_df = initial_transformation(mainorder_df, batchbom_df, cm, id=None)

    order_set = mainorder_df[~mainorder_df["UOM1"].isin(["NOS", "PR"])].copy()
    order_single = mainorder_df[mainorder_df["UOM1"].isin(["NOS", "PR"])].copy()

    # Move some SET rows to singles (V/F logic)
    move_mask = (order_set["UOM1"] == "SET") & (order_set["Product"].str[6].isin(["V", "F"]))
    set_to_move = order_set.loc[move_mask].copy()
    order_set = order_set.loc[~move_mask].copy()
    set_to_move.loc[set_to_move["Product"].str[6] == "V", "Qty"] = 2
    order_single = pd.concat([order_single, set_to_move], ignore_index=True)

    # ---- Singles: qty exception + Min/Max Wt + batch number updates ----
    order_single = handle_bangle_qty_exception(order_single, cm)

    need = {"Product Code", "Product Min Tol WT", "Product Max Tol WT"}
    if not need.issubset(batchbom_df.columns):
        raise ValueError("BatchBOM is missing required columns: 'Product Code','Product Min Tol WT','Product Max Tol WT'")

    tol = batchbom_df[["Product Code", "Product Min Tol WT", "Product Max Tol WT"]].drop_duplicates()
    order_single = order_single.merge(tol, how="left", on="Product Code")
    order_single.rename(columns={"Product Min Tol WT": "MinWt", "Product Max Tol WT": "MaxWt"}, inplace=True)
    order_single = order_single.assign(BatchNo=order_single["Product"])

    # Apply batch rules & WHI-ROS color fix
    order_single = update_order_dataframe(order_single, gcmax_df, whiteros_df, document_id=None, status="SINGLE ORDER")
    order_single["ProdCode"] = order_single["BatchNo"]
    pg_mask_single = order_single['ProdCode'].astype(str).str.endswith('00', na=False)
    order_single.loc[pg_mask_single, 'Stamping'] = 'LOGO, DH'

    # ---- Tag Speed Designs ----
    try:
        speed_df = fetch_speed_designs()
        if not speed_df.empty and "ProductCode" in speed_df.columns:
            speed_codes = set(speed_df["ProductCode"].astype(str).str.strip())
            order_single["IsSpeed"] = order_single["Product"].astype(str).str.strip().isin(speed_codes)
        else:
            order_single["IsSpeed"] = False
        logger.info(f"Speed tagging complete. Speed rows: {order_single['IsSpeed'].sum()}")
    except Exception as e:
        logger.warning(f"Speed tagging failed, defaulting to non-speed: {e}")
        order_single["IsSpeed"] = False

    # ---- Singles: Split MTR vs non-MTR, then COMBINE Noose+Buffer for MTR ----
    order_single_withoutmtr = order_single[order_single["TitanCollection"] != "MTR"].copy()
    order_nb_single = order_single[order_single["TitanCollection"] == "MTR"].copy()

    # Combine Noose + Buffer -> single DataFrame
    noose_single = None
    if not order_nb_single.empty:
        n_single, b_single = splitting_mtr_into_n_and_b(order_nb_single, noosebuffer_df)
        parts = [df for df in (n_single, b_single) if df is not None and not df.empty]
        if parts:
            noose_single = pd.concat(parts, ignore_index=True)
        logger.debug(f"Combined Singles MTR Noose+Buffer: rows={0 if noose_single is None else len(noose_single)}")

    # ---- Sets flow ----
    split_dfs = None
    if not order_set.empty:
        order_set = order_set.copy()
        order_set["number"] = range(1, len(order_set) + 1)
        order_set = process_description_general(order_set)

        # Expand sets
        expanded = []
        for _, row in order_set.iterrows():
            expanded.extend(add_rows_based_on_product(row))
        if not expanded:
            final_expanded_orders_set_df = pd.DataFrame(columns=order_set.columns.tolist() + ["BatchNo"])
        else:
            expanded_orders_set_df = pd.DataFrame(expanded)

            expanded_orders_set_df = process_exceptions(expanded_orders_set_df)
            final_expanded_orders_set_df = process_and_update_batchnos(expanded_orders_set_df, cm)
            final_expanded_orders_set_df = map_and_calculate_weights(final_expanded_orders_set_df, cm)
            final_expanded_orders_set_df[["MinWt", "MaxWt"]] = determine_weight_ranges_vectorized(final_expanded_orders_set_df)
            final_expanded_orders_set_df["Product77th"] = final_expanded_orders_set_df["BatchNo"].str[6]

            # If letter is in N/P/G/K/F/Y: force 10th char to 'A'
            mask = final_expanded_orders_set_df["Product77th"].isin(["N", "P", "G", "K", "F", "Y"])
            final_expanded_orders_set_df.loc[mask, "BatchNo"] = (
                final_expanded_orders_set_df.loc[mask, "BatchNo"].str[:10] + "A" +
                final_expanded_orders_set_df.loc[mask, "BatchNo"].str[11:]
            )

            final_expanded_orders_set_df = process_finding_set(final_expanded_orders_set_df)
            final_expanded_orders_set_df = update_order_dataframe(
                final_expanded_orders_set_df, gcmax_df, whiteros_df, document_id=None, status="SET ORDER"
            )
            final_expanded_orders_set_df["ProdCode"] = final_expanded_orders_set_df["BatchNo"]
            pg_mask_set = final_expanded_orders_set_df['ProdCode'].astype(str).str.endswith('00', na=False)
            final_expanded_orders_set_df.loc[pg_mask_set, 'Stamping'] = 'LOGO, DH'

            # Build split_dfs for output sheets
            split_dfs = {}
            if not final_expanded_orders_set_df.empty:
                mtr_rows = final_expanded_orders_set_df[final_expanded_orders_set_df["TitanCollection"] == "MTR"]
                non_mtr_rows = final_expanded_orders_set_df[final_expanded_orders_set_df["TitanCollection"] != "MTR"]

                prefix_mapping = {"50": "18KT", "55": "14kt", "59": "18kt"}

                # MTR rows → COMBINED Noose-set_*
                if not mtr_rows.empty:
                    noose_set, buffer_set = splitting_mtr_into_n_and_b(mtr_rows, noosebuffer_df)
                    combined_sets = pd.concat(
                        [df for df in (noose_set, buffer_set) if df is not None and not df.empty],
                        ignore_index=True
                    ) if (noose_set is not None or buffer_set is not None) else pd.DataFrame()

                    if not combined_sets.empty:
                        for product_prefix, split_df in combined_sets.groupby(combined_sets["Product"].str[:2]):
                            sheet_name = f"Noose-set_{prefix_mapping.get(product_prefix, 'Noose-set')}"
                            split_dfs[sheet_name] = create_remarks_for_sets(split_df)

                # Non-MTR rows grouped by (prefix, UOM1) — unchanged
                if not non_mtr_rows.empty:
                    for (product_prefix, uom1), split_df in non_mtr_rows.groupby(
                        [non_mtr_rows["Product"].str[:2], "UOM1"]
                    ):
                        sheet_name = f"{prefix_mapping.get(product_prefix, product_prefix)}_{uom1}-set"
                        split_dfs[sheet_name] = create_remarks_for_sets(split_df)

    # ---- Save to Excel (in-memory) ----
    base, ext = os.path.splitext(file_name)  # ("JOBWORK WIP 30.08.2025 (1)", ".xlsx")

    # Remove " (digits)" at the end of the base name
    base = re.sub(r"\s\(\d+\)$", "", base).strip()
    file_name = base + ext

    output_name = f"Processed {file_name}"
    
    with tempfile.TemporaryDirectory() as td:
        out_path = os.path.join(td, output_name)

        # Pass the COMBINED Singles MTR as n_single, and omit b_single
        uploadfile_name, status = save_to_excel_with_sheets(
            order_single_withoutmtr, plating_value, out_path,
            split_dfs=split_dfs,
            n_single=noose_single if 'noose_single' in locals() else None,
            b_single=None
        )

        if isinstance(uploadfile_name, str) and status == "File transformation was successful.":
            with open(uploadfile_name, "rb") as f:
                data = f.read()
            return output_name, io.BytesIO(data)
        else:
            raise RuntimeError("Excel creation failed.")
