import pandas as pd
import logging

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

def add_rows_based_on_product(row):
    try:
        row_substitution = {
            '0': ['G', 'S'],
            '1': ['P', 'S'],
            '2': ['S', 'N'],
            '3': ['N', 'S', 'V'],
            '4': ['N', 'S', 'V', 'O'],
            '5': ['N', 'S', 'V', 'O', 'K'],
            '6': ['N', 'S', 'V', 'O', 'K', 'F'],
            '7': ['N', 'S', 'V', 'O', 'K', 'F', 'Y'],
            'T': ['Y', 'S']
        }
        product = row['Product']
        product_digit = product[6]

        if product_digit == 'V':
            row['BatchNo'] = row['ReqNo']
            row['Qty'] = 2
            return [row.copy()]
        if product_digit.isalpha() and product_digit != 'T':
            row['BatchNo'] = row['ReqNo']
            return [row.copy()]
        if product_digit in row_substitution:
            subs = row_substitution[product_digit]
        elif product_digit == '8':
            return [row]
        else:
            raise ValueError(f"Unexpected digit '{product_digit}' in Product code.")

        new_rows = []
        for sub in subs:
            new_product = product[:6] + sub + product[7:]
            new_row = row.copy()
            new_row['BatchNo'] = new_product
            new_rows.append(new_row)
        return new_rows
    except Exception as e:
        logger.error(f"add_rows_based_on_product error: {e}")
        return []

def validate_and_replace_style_code(batchno, reference_df):
    try:
        style_code = batchno[2:9]
        if style_code in reference_df['Client Style No'].values:
            return batchno
        for replacement_char in ['D', 'H', 'J']:
            modified = batchno[:6] + replacement_char + batchno[7:]
            if modified[2:9] in reference_df['Client Style No'].values:
                return modified
        return batchno
    except Exception as e:
        logger.error(f"validate_and_replace_style_code error: {e}")
        return batchno

def process_and_update_batchnos(df, reference_df):
    try:
        s_rows = df[df['BatchNo'].str[6] == 'S'].copy()
        s_rows.loc[:, 'BatchNo'] = s_rows['BatchNo'].apply(lambda b: validate_and_replace_style_code(b, reference_df))
        updated = pd.concat([df[df['BatchNo'].str[6] != 'S'], s_rows], ignore_index=True)
        return updated
    except Exception as e:
        logger.error(f"process_and_update_batchnos error: {e}")
        return df

def map_and_calculate_weights(df, reference_df, group_col='number'):
    try:
        gross_wt_mapping = dict(zip(reference_df['Client Style No'], reference_df['Gross Wt']))
        df['Client Style No'] = df['BatchNo'].str[2:9]
        df['Gross Wt'] = df['Client Style No'].map(gross_wt_mapping)
        df['Total Weight'] = df.groupby(group_col)['Gross Wt'].transform('sum')
        return df
    except Exception as e:
        logger.error(f"map_and_calculate_weights error: {e}")
        return df

def determine_weight_ranges_vectorized(df):
    product_mask = df['ReqNo'].str.startswith(('55', 'EH', 'UH'))
    gold_mask = df['ReqNo'].str.startswith(('51'))
    df['MinWt'] = df['Gross Wt'] * 0.70
    df['MaxWt'] = df['Gross Wt'] * 1.30
    df.loc[product_mask, 'MinWt'] = df['Gross Wt'] * 0.90
    df.loc[product_mask, 'MaxWt'] = df['Gross Wt'] * 1.10

    df.loc[df['Total Weight'] <= 10.000, 'MaxWt'] = df['Gross Wt'] * 1.30
    df.loc[(df['Total Weight'] > 10.000) & (df['Total Weight'] <= 15.000), 'MaxWt'] = df['Gross Wt'] * 1.15
    df.loc[(df['Total Weight'] > 15.000) & (df['Total Weight'] <= 50.000), 'MaxWt'] = df['Gross Wt'] * 1.10
    df.loc[df['Total Weight'] > 50.000, 'MaxWt'] = df['Gross Wt'] * 1.07

    gold_tolerances = [
        (0.001, 1.5, 0.80, 1.15),
        (1.51, 3.0, 0.85, 1.15),
        (3.001, 5.0, 0.85, 1.10),
        (5.001, 10.0, 0.85, 1.10),
        (10.001, 15.0, 0.90, 1.07),
        (15.001, 25.0, 0.925, 1.05),
        (25.001, 50.0, 0.95, 1.025),
        (50.001, 75.0, 0.965, 1.015),
        (75.001, 100.0, 0.97, 1.015),
        (100.001, 9999.0, 0.975, 1.015)
    ]
    if gold_mask.any():
        for min_wt, max_wt, min_factor, max_factor in gold_tolerances:
            mask = gold_mask & (df['Total Weight'].between(min_wt, max_wt))
            df.loc[mask, 'MinWt'] = df['Gross Wt'] * min_factor
            df.loc[mask, 'MaxWt'] = df['Gross Wt'] * max_factor

    df['MinWt'] = df['MinWt'].round(3)
    df['MaxWt'] = df['MaxWt'].round(3)
    return df[['MinWt', 'MaxWt']]

def create_remarks_for_sets(df):
    try:
        if 'number' not in df.columns:
            raise ValueError("'number' column is missing")
        df['Remarks'] = ''
        grouped = df.groupby('number')
        for set_idx, (number, group) in enumerate(grouped, start=1):
            product_code_segment = group.iloc[0]['Product'][2:9]
            remark = f'SET - {set_idx}, {product_code_segment}'
            df.loc[group.index, 'Remarks'] = remark
        return df
    except Exception as e:
        logger.error(f"create_remarks_for_sets error: {e}")
        return df
