import pandas as pd
import logging
import traceback

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

def process_exceptions(df):
    try:
        st4_exceptions = df[(df['UOM1'] == 'ST4') & (df['O_present'] == 0)]
        if not st4_exceptions.empty:
            try:
                df = handle_exceptions_st4(df)
            except Exception as e:
                logger.error(f"ST4 exceptions error: {e}\n{traceback.format_exc()}")
        st5_exceptions = df[(df['UOM1'] == 'ST5') & ((df['K_present'] == 0) | (df['O_present'] == 0))]
        if not st5_exceptions.empty:
            try:
                df = handle_exceptions_st5(df)
            except Exception as e:
                logger.error(f"ST5 exceptions error: {e}\n{traceback.format_exc()}")
    except Exception as e:
        logger.error(f"process_exceptions error: {e}\n{traceback.format_exc()}")

    try:
        df = set_sizeupdate(df)
    except Exception as e:
        logger.error(f"size_update error: {e}\n{traceback.format_exc()}")
    return df

def handle_exceptions_st4(df):
    try:
        df_copy = df.copy().reset_index(drop=True)
        st4 = df_copy[(df_copy['UOM1'] == 'ST4') & (df_copy['O_present'] == 0)]
        for idx, row in st4.iterrows():
            batchno = row['BatchNo']
            if isinstance(batchno, str) and len(batchno) > 6 and batchno[6] == 'O':
                repl = 'O'
                if row['Y_present'] == 1: repl = 'Y'
                elif row['K_present'] == 1: repl = 'K'
                elif row['F_present'] == 1: repl = 'F'
                new_batchno = batchno[:6] + repl + batchno[7:]
                df_copy.loc[idx, 'BatchNo'] = new_batchno
        return df_copy
    except Exception as e:
        logger.error(f"handle_exceptions_st4 error: {e}\n{traceback.format_exc()}")
        return df

def handle_exceptions_st5(df):
    try:
        df_copy = df.copy().reset_index(drop=True)
        st5 = df_copy[(df_copy['UOM1'] == 'ST5') & ((df_copy['K_present'] == 0) | (df_copy['O_present'] == 0))]
        for idx in st5.index:
            row = df_copy.loc[idx]
            batchno = row['BatchNo']
            new_batchno = batchno
            if row['K_present'] == 0 and row['O_present'] == 0:
                replacement_k = 'Y' if row['Y_present'] == 1 else 'O'
                replacement_o = 'F' if row['F_present'] == 1 else 'O'
                new_batchno = batchno[:6] + replacement_o + batchno[7:8] + replacement_k + batchno[9:]
            elif row['O_present'] == 0 and batchno[6] == 'O':
                repl = 'Y' if row['Y_present'] == 1 else 'F' if row['F_present'] == 1 else 'O'
                new_batchno = batchno[:6] + repl + batchno[7:]
            elif row['K_present'] == 0 and batchno[6] == 'K':
                repl = 'Y' if row['Y_present'] == 1 else 'F' if row['F_present'] == 1 else 'O'
                new_batchno = batchno[:6] + repl + batchno[7:]
            df_copy.loc[idx, 'BatchNo'] = new_batchno
        return df_copy
    except Exception as e:
        logger.error(f"handle_exceptions_st5 error: {e}\n{traceback.format_exc()}")
        return df

def set_sizeupdate(df):
    try:
        df_copy = df.copy().reset_index(drop=True)
        for idx in df_copy.index:
            row = df_copy.loc[idx]
            batchno = row['BatchNo']
            seventh = batchno[6]
            new_batchno = batchno
            if seventh == 'V':
                new_batchno = batchno[:9] + str(row['V_size']) + batchno[10:]
            elif seventh == 'F':
                new_batchno = batchno[:9] + str(row['F_size']) + batchno[10:]
            elif seventh == 'Y':
                if row['UOM1'] != 'SET':
                    new_batchno = batchno[:9] + str(row['Y_size']) + batchno[10:]
            elif seventh == 'O':
                new_batchno = batchno[:10] + str(row['O_finding']) + batchno[11:]
            df_copy.loc[idx, 'BatchNo'] = new_batchno
        return df_copy
    except Exception as e:
        logger.error(f"set_sizeupdate error: {e}\n{traceback.format_exc()}")
        return df
