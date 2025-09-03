import pandas as pd
import logging
import traceback

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

required_columns = [
    'Customer','OrderType','MakeType','OrderDate','DelDate','MfgDate','DiaReqDate','OrderBy',
    'OrderRemarks','BatchNo','ProdCode','LineId','CatelogNo/Style No','MetalShape','Purity',
    'METALCOLOR','Qty','ItemSize','Stamping','CertName','Remarks','DMetalGroup','DMetalShape',
    'PLATING','MinWt','MaxWt','DesignProductionInstruction','CustomerProductionInstruction',
    'OrderNumber','ReqNo','VendorSite','TitanCollection','TitanJobworkNo','TitanDVRNO',
    'TitanOfflineNo','TitanTOCOrderType'
]

def ensure_required_columns(df, required_columns):
    try:
        for col in required_columns:
            if col not in df.columns:
                df[col] = ''
        return df[required_columns]
    except Exception as e:
        logger.error(f"ensure_required_columns error: {e}\n{traceback.format_exc()}")
        raise


def save_to_excel_with_sheets(order_single, plating_value, file_name, split_dfs=None, n_single=None, b_single=None):
    """
    Writes:
      - Singles:
          Single_{prefix}: non-plain-gold, non-speed rows, with 59 merged into 50 (=> Single_59 is not created)
          Speed_{prefix}:  speed rows, with 59 merged into 50 (=> Speed_59 is not created)
          <mapped>_PlainGold_Single: ProdCode endswith '00'
      - Sets (from split_dfs):
          original set sheets MINUS any plain-gold rows
          <mapped>_PlainGold_Set: gathered from all sets where ProdCode endswith '00'
    """
    try:
        prefix_mapping = {"50": "18KT", "55": "14kt", "59": "18kt"}  # used for PlainGold sheet names

        order_single = order_single.copy()
        order_single['PLATING'] = plating_value

        # --- Singles: split into plain-gold vs others by ProdCode ---
        pg_mask_single = order_single['ProdCode'].astype(str).str.endswith('00', na=False)
        singles_plain = order_single.loc[pg_mask_single].copy()
        singles_other = order_single.loc[~pg_mask_single].copy()

        # Ensure stamping for plain gold singles
        if not singles_plain.empty:
            singles_plain['Stamping'] = 'LOGO, DH'

        with pd.ExcelWriter(file_name, engine='xlsxwriter') as writer:
            # ===== Singles (non-plain-gold): merge 59 into 50 =====
            if not singles_other.empty:
                singles_other = singles_other[singles_other['ReqNo'].astype(str).str.len() >= 10].copy()

                # Compute original 2-char prefix and the TARGET prefix (collapse 59 -> 50)
                singles_other['__prefix__'] = singles_other['ReqNo'].astype(str).str[:2]
                singles_other['__target_prefix__'] = singles_other['__prefix__'].replace({'59': '50'})

                if 'IsSpeed' in singles_other.columns:
                    # Non-speed: write Single_{target_prefix}
                    non_speed = singles_other[~singles_other['IsSpeed']].copy()
                    for target_prefix, sub in non_speed.groupby('__target_prefix__'):
                        if sub.empty:
                            continue
                        out = ensure_required_columns(sub.drop(columns=['__prefix__','__target_prefix__']), required_columns)
                        sheet_name = f'Single_{target_prefix}'
                        logger.info(f"Writing {sheet_name} (merged prefixes {sorted(sub['__prefix__'].unique())}) rows={len(out)}")
                        out.to_excel(writer, sheet_name=sheet_name, index=False)

                    # Speed: write Speed_{target_prefix}
                    speed = singles_other[singles_other['IsSpeed']].copy()
                    for target_prefix, sub in speed.groupby('__target_prefix__'):
                        if sub.empty:
                            continue
                        out = ensure_required_columns(sub.drop(columns=['__prefix__','__target_prefix__']), required_columns)
                        sheet_name = f'Speed_{target_prefix}'
                        logger.info(f"Writing {sheet_name} (merged prefixes {sorted(sub['__prefix__'].unique())}) rows={len(out)}")
                        out.to_excel(writer, sheet_name=sheet_name, index=False)
                else:
                    # No IsSpeed flag -> write Single_{target_prefix} only
                    for target_prefix, sub in singles_other.groupby('__target_prefix__'):
                        if sub.empty:
                            continue
                        out = ensure_required_columns(sub.drop(columns=['__prefix__','__target_prefix__']), required_columns)
                        sheet_name = f'Single_{target_prefix}'
                        logger.info(f"Writing {sheet_name} (merged prefixes {sorted(sub['__prefix__'].unique())}) rows={len(out)}")
                        out.to_excel(writer, sheet_name=sheet_name, index=False)

            # ===== Singles (PlainGold) =====
            if not singles_plain.empty:
                for pfx, sub in singles_plain.groupby(singles_plain['ProdCode'].astype(str).str[:2]):
                    mapped = prefix_mapping.get(pfx, pfx)
                    pg_sheet = f'{mapped}_PlainGold_Single'
                    out = ensure_required_columns(sub, required_columns)
                    logger.info(f"Writing {pg_sheet} rows={len(out)}")
                    out.to_excel(writer, sheet_name=pg_sheet, index=False)

            # ===== Sets (split_dfs) =====
            plain_gold_sets = {}
            if split_dfs:
                for sheet_name, split_df in split_dfs.items():
                    split_df = split_df.copy()
                    split_df['PLATING'] = plating_value

                    # Peel off plain-gold rows
                    mask_pg = split_df['ProdCode'].astype(str).str.endswith('00', na=False)
                    pg_rows = split_df.loc[mask_pg].copy()
                    keep_rows = split_df.loc[~mask_pg].copy()

                    # keep_rows → go to original sheet
                    if not keep_rows.empty:
                        default_priority = {'G': 1, 'P': 1, 'N': 1, 'D': 2, 'S': 2, 'V': 3, 'O': 4, 'K': 5, 'F': 6, 'Y': 7}
                        set_priority     = {'G': 1, 'P': 1, 'N': 1, 'D': 2, 'S': 2, 'V': 3, 'O': 4, 'K': 5, 'F': 6, 'Y': 1}
                        priority = set_priority if ('UOM1' in keep_rows.columns and (keep_rows['UOM1'] == 'SET').any()) else default_priority

                        if 'Product77th' in keep_rows.columns:
                            keep_rows['Priority'] = keep_rows['Product77th'].map(priority).fillna(0)
                        keep_rows['ProdCode'] = keep_rows['BatchNo']
                        if 'number' in keep_rows.columns and 'Priority' in keep_rows.columns:
                            keep_rows = keep_rows.sort_values(by=['number', 'Priority']).reset_index(drop=True)

                        out = ensure_required_columns(keep_rows, required_columns)
                        logger.info(f"Writing {sheet_name} rows={len(out)}")
                        out.to_excel(writer, sheet_name=sheet_name, index=False)

                    # pg_rows → collect into <mapped>_PlainGold_Set
                    if not pg_rows.empty:
                        pg_rows['Stamping'] = 'LOGO, DH'
                        for pfx, sub in pg_rows.groupby(pg_rows['ProdCode'].astype(str).str[:2]):
                            mapped = prefix_mapping.get(pfx, pfx)
                            key = f'{mapped}_PlainGold_Set'
                            plain_gold_sets[key] = pd.concat([plain_gold_sets.get(key, pd.DataFrame()), sub], ignore_index=True)

                # Write the PlainGold Set sheets
                for key, df_pg in plain_gold_sets.items():
                    default_priority = {'G': 1, 'P': 1, 'N': 1, 'D': 2, 'S': 2, 'V': 3, 'O': 4, 'K': 5, 'F': 6, 'Y': 7}
                    set_priority     = {'G': 1, 'P': 1, 'N': 1, 'D': 2, 'S': 2, 'V': 3, 'O': 4, 'K': 5, 'F': 6, 'Y': 1}
                    priority = set_priority if ('UOM1' in df_pg.columns and (df_pg['UOM1'] == 'SET').any()) else default_priority

                    if 'Product77th' in df_pg.columns:
                        df_pg['Priority'] = df_pg['Product77th'].map(priority).fillna(0)
                    df_pg['ProdCode'] = df_pg['BatchNo']
                    if 'number' in df_pg.columns and 'Priority' in df_pg.columns:
                        df_pg = df_pg.sort_values(by=['number', 'Priority']).reset_index(drop=True)

                    out = ensure_required_columns(df_pg, required_columns)
                    logger.info(f"Writing {key} rows={len(out)}")
                    out.to_excel(writer, sheet_name=key, index=False)

            if n_single is not None and not n_single.empty:
                n_single = n_single.copy()
                n_single['PLATING'] = plating_value

                # ---- REMOVE 'LOGO,' PREFIX IN STAMPING FOR NOOSE SINGLE ----
                if 'Stamping' in n_single.columns:
                    # Strip any case-variant of 'logo' at the start, with optional comma and spaces
                    n_single['Stamping'] = (
                        n_single['Stamping']
                        .astype(str)
                        .str.replace(r'(?i)^\s*logo\s*,\s*', '', regex=True)
                        .str.strip()
                    )

                out = ensure_required_columns(n_single, required_columns)
                out.to_excel(writer, sheet_name='Noose single', index=False)

            if b_single is not None and not b_single.empty:
                b_single = b_single.copy()
                b_single['PLATING'] = plating_value
                out = ensure_required_columns(b_single, required_columns)
                out.to_excel(writer, sheet_name='B single', index=False)

# ... rest unchanged ...

        return file_name, "File transformation was successful."
    except Exception as e:
        logger.error(f"save_to_excel_with_sheets error: {e}\n{traceback.format_exc()}")
        merged_df = pd.DataFrame()
        try:
            frames = [order_single]
            if split_dfs: frames.extend(list(split_dfs.values()))
            if n_single is not None: frames.append(n_single)
            if b_single is not None: frames.append(b_single)
            frames = [f for f in frames if f is not None]
            if frames:
                merged_df = pd.concat(frames, ignore_index=True)
        except:
            pass
        return merged_df, "An error occurred, but merged DataFrame returned for review."
