import pandas as pd
import logging
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

def update_batch_number(df, gcmax_df):
    try:
        if 'BatchNo' not in df.columns:
            raise KeyError("'BatchNo' column not found in the dataset.")
        if 'Sku' not in gcmax_df.columns:
            raise KeyError("'Sku' column not found in the gcmax dataset.")
        sku_set = set(gcmax_df['Sku'])

        def replace_batch_no(batch_no):
            try:
                twelfth_char = batch_no[11]
                if twelfth_char not in ['B', 'G']:
                    return batch_no
                batch_sku = batch_no[2:9]
                if batch_sku in sku_set:
                    return batch_no[:2] + '0000' + batch_no[6:]
                return batch_no
            except Exception as e:
                print(f"Error processing batch_no {batch_no}: {e}")
                return batch_no

        df['BatchNo'] = df['BatchNo'].map(replace_batch_no)
        return df
    except Exception as e:
        print(f"An error occurred: {e}")

def process_metal_color_whiteros(df, whiteros_df):
    try:
        whi_ros_df = df[df['METALCOLOR'] == 'WHI-ROS'].copy()
        whi_ros_df['Batch_Part'] = whi_ros_df['BatchNo'].str[2:9]
        merged_df = pd.merge(
            whi_ros_df,
            whiteros_df.drop_duplicates(subset=['Client Style No']),
            left_on='Batch_Part',
            right_on='Client Style No',
            how='left'
        )
        merged_df['Remark'].fillna('Only Single Color', inplace=True)
        mask_two_tone = merged_df['Remark'] == 'TWO TONE'
        merged_df.loc[~mask_two_tone, 'METALCOLOR'] = 'ROS'
        df.loc[df['METALCOLOR'] == 'WHI-ROS', 'METALCOLOR'] = merged_df['METALCOLOR'].values
        return df
    except Exception as e:
        logger.error(f"process_metal_color_whiteros error: {e}")
        return df

def update_gain(df):
    try:
        if 'BatchNo' not in df.columns:
            raise KeyError("'BatchNo' column not found in the dataset.")
        def process_batch_no(batch_no):
            try:
                if batch_no[:2] == '59':
                    new_batch_no = batch_no[:2] + 'GAIN' + batch_no[6:]
                    if batch_no[6] == 'Y':
                        tenth_char = batch_no[9]
                        new_batch_no = new_batch_no[:2] + tenth_char + 'AIN' + new_batch_no[6:]
                    return new_batch_no
                return batch_no
            except Exception as e:
                print(f"Error processing batch_no {batch_no}: {e}")
                return batch_no
        df['BatchNo'] = df['BatchNo'].map(lambda x: process_batch_no(x))
        return df
    except Exception as e:
        print(f"An error occurred: {e}")

def update_y(df):
    def process_batchno(batchno):
        if pd.isna(batchno):
            logger.warning("NaN BatchNo, skipping")
            return batchno
        if len(batchno) >= 7 and batchno[6] == 'Y':
            if len(batchno) >= 10 and batchno[9] != 'E':
                return batchno[:2] + batchno[9] + batchno[3:]
        return batchno
    df['BatchNo'] = df['BatchNo'].apply(process_batchno)
    return df

import traceback

def update_order_dataframe(df, gcmax_df, whiteros_df, document_id=None, status=None):
    try:
        df = update_batch_number(df, gcmax_df)
        df = process_metal_color_whiteros(df, whiteros_df)

        if df['BatchNo'].str.startswith('59', na=False).any():
            df = update_gain(df)

        condition_y = df['BatchNo'].notna() & df['BatchNo'].str[6].eq('Y')
        if condition_y.any():
            df = update_y(df)

        df['ProdCode'] = df['BatchNo']
        return df
    except Exception as e:
        tb_str = traceback.format_exception(type(e), e, e.__traceback__)
        tb_message = ''.join(tb_str)
        logger.error(f'Error in update_order_dataframe: {tb_message}')
        raise
