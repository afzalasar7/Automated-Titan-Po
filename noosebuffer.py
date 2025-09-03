# import pandas as pd
# import logging
# logger = logging.getLogger(__name__)

# def splitting_mtr_into_n_and_b(mtr_rows, additional_df):
#     """
#     Split MTR rows into Noos/Buffer via additional_df[['SKU','Bifurcation']]
#     """
#     try:
#         merged = pd.merge(mtr_rows, additional_df[['SKU', 'Bifurcation']], left_on='Product', right_on='SKU', how='left')
#         noose_set = merged[(merged['Bifurcation'] == 'Noos') | (merged['Bifurcation'].isnull())]
#         buffer_set = merged[merged['Bifurcation'] == 'Buffer']
#         return noose_set, buffer_set
#     except Exception as e:
#         logger.error(f"Error splitting MTR rows: {e}")
#         return pd.DataFrame(), pd.DataFrame()

import pandas as pd
import logging

logging.basicConfig(
    filename="pipeline_debug.log",   # log file path
    filemode="w",                    # overwrite each run (use "a" to append)
    level=logging.DEBUG,             # capture DEBUG, INFO, WARNING, ERROR
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def splitting_mtr_into_n_and_b(mtr_rows, additional_df):
    """
    Split MTR rows into Noos/Buffer via additional_df[['SKU','Bifurcation']]
    Case-insensitive, whitespace-trimmed.
    """
    try:
        if mtr_rows is None or mtr_rows.empty:
            logger.debug("DEBUG[MTR] splitting_mtr_into_n_and_b -> mtr_rows EMPTY")
            return pd.DataFrame(), pd.DataFrame()
        if additional_df is None or additional_df.empty:
            logger.debug("DEBUG[MTR] splitting_mtr_into_n_and_b -> additional_df EMPTY; default all to Noos")
            return mtr_rows.copy(), pd.DataFrame()

        # Normalize join keys
        left = mtr_rows.copy()
        left['Product_norm'] = left['Product'].astype(str).str.strip().str.upper()

        right = additional_df.copy()
        if 'SKU' not in right.columns or 'Bifurcation' not in right.columns:
            logger.warning("DEBUG[MTR] splitting_mtr_into_n_and_b -> additional_df missing SKU/Bifurcation")
            return mtr_rows.copy(), pd.DataFrame()

        right['SKU_norm'] = right['SKU'].astype(str).str.strip().str.upper()
        right['Bifurcation_norm'] = right['Bifurcation'].astype(str).str.strip().str.upper()

        merged = pd.merge(
            left, right[['SKU_norm', 'Bifurcation_norm']],
            left_on='Product_norm', right_on='SKU_norm', how='left'
        )

        vc = merged['Bifurcation_norm'].value_counts(dropna=False).to_dict()
        logger.debug(f"DEBUG[MTR] splitting_mtr_into_n_and_b: merged={len(merged)}, "
                     f"Bifurcation_norm counts={vc}")

        # Case-insensitive split
        noose_mask  = (merged['Bifurcation_norm'].isna()) | (merged['Bifurcation_norm'].eq('NOOS'))
        buffer_mask = merged['Bifurcation_norm'].eq('BUFFER')

        noose_set  = merged.loc[noose_mask].drop(columns=['Product_norm', 'SKU_norm', 'Bifurcation_norm'])
        buffer_set = merged.loc[buffer_mask].drop(columns=['Product_norm', 'SKU_norm', 'Bifurcation_norm'])

        logger.debug(f"DEBUG[MTR] -> Noos rows={len(noose_set)}, Buffer rows={len(buffer_set)}")
        return noose_set, buffer_set

    except Exception as e:
        logger.error(f"Error splitting MTR rows: {e}")
        return pd.DataFrame(), pd.DataFrame()
