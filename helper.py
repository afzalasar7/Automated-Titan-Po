import pandas as pd
from datetime import datetime, timedelta
import logging
import pytz
from io import BytesIO
import streamlit as st

pd.set_option('display.max_column', None)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

def duplicate_rows_by_qty(df, clientmaster_df):
    try:
        qty_condition = df["Qty"] > 1
        if qty_condition.any():
            exception_condition = (df["Product"].str[6] == "V") & qty_condition
            if exception_condition.any():
                logger.info('Adjusting V-bangle quantity (MAGNET remark)')
                df.loc[exception_condition, "Mapped Style"] = df.loc[exception_condition, "Product"].str[2:9]
                mapped_condition = (
                    df.loc[exception_condition, "Mapped Style"].isin(
                        clientmaster_df.loc[clientmaster_df["Remark"] == "MAGNET", "Client Style No"]
                    )
                )
                df.loc[exception_condition & mapped_condition, "Qty"] = 1

            df_expanded = df.loc[df.index.repeat(df['Qty'])]
            df_expanded = df_expanded.reset_index(drop=True)
            df_expanded['Qty'] = 1
            return df_expanded
        return df
    except Exception as e:
        logger.error(f'Error in duplicate_rows_by_qty: {e}')
        raise

def change_date(date_val, days):
    """Format-agnostic date shifter (kept for general use)."""
    try:
        if pd.isna(date_val):
            return None

        # Already a datetime/date?
        if isinstance(date_val, (datetime, )):
            date_obj = date_val
        else:
            # Try multiple string formats; fall back to pandas
            for fmt in ("%d-%b-%y", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
                try:
                    date_obj = datetime.strptime(str(date_val), fmt)
                    break
                except ValueError:
                    continue
            else:
                date_obj = pd.to_datetime(date_val, errors="coerce")
                if pd.isna(date_obj):
                    return None

        adjusted_date = date_obj + timedelta(days=days)
        return adjusted_date.strftime('%d-%b-%y')
    except Exception as e:
        logger.error(f'Error changing date {date_val}: {e}')
        return None


def _subtract_non_sunday_days(d, k: int):
    """Go back k days; if result lands on Sunday, subtract one more day."""
    if pd.isna(d):
        return None
    result = d - timedelta(days=k)
    if result.weekday() == 6:  # Sunday
        result = result - timedelta(days=1)
    return result

def _add_non_sunday_days(d, k: int):
    """Go forward k days; if result lands on Sunday, add one more day."""
    if pd.isna(d):
        return None
    result = d + timedelta(days=k)
    if result.weekday() == 6:  # Sunday
        result = result + timedelta(days=1)
    return result

def add_date_columns(df):
    try:
        india_tz = pytz.timezone('Asia/Kolkata')
        today = datetime.now(india_tz).date()

        # Normalize source columns to date (drop time)
        df['OrderDate'] = pd.to_datetime(df['JO Date'], errors='coerce').dt.date
        df['DelDate']   = pd.to_datetime(df['Target Date'], errors='coerce').dt.date

        # If OrderDate is not today (or NaT), set to today
        def _coerce_order(x):
            if pd.isna(x) or x != today:
                return today
            return x
        df['OrderDate'] = df['OrderDate'].apply(_coerce_order)

        # MfgDate: DelDate minus 2 non-Sunday days
        df['MfgDate'] = df['DelDate'].apply(lambda x: _subtract_non_sunday_days(x, 2) if pd.notna(x) else None)

        # DiaReqDate: OrderDate + 2 calendar days (Sundays allowed)
        df['DiaReqDate'] = df['OrderDate'].apply(lambda x: _add_non_sunday_days(x, 2) if pd.notna(x) else None)


        # Format to '22-Sep-25'
        for c in ['OrderDate', 'DelDate', 'MfgDate', 'DiaReqDate']:
            df[c] = df[c].apply(lambda d: d.strftime('%d-%b-%y') if pd.notna(d) else '')

        return df
    except Exception as e:
        logger.error(f'Error in add_date_columns: {e}')
        raise


def initial_transformation(df, df1, clientmaster_df, id=None):
    try:
        # Fixed columns
        df['Customer'] = 'TCL'
        df['OrderType'] = 'ORDER'
        df['MakeType'] = 'CASTING'
        df['OrderBy'] = '298'
        df['MetalShape'] = 'gold'
        df['DMetalGroup'] = 'diamond'
        df['DMetalShape'] = 'RD'
        df['OrderRemarks'] = df['JO No']
        df['LineId'] = df['Batch Number']
        df['TitanCollection'] = df['TOC Order Type']
        df['TitanJobworkNo'] = df['JO No']
        df['TitanOfflineNo'] = df['OL Num']
        df["ReqNo"] = df["Product"]
        df['ItemSize'] = df["Product"].str.slice(9, 10)

        df['Stamping'] = df['Product'].apply(determine_stamping)
        df['Purity'] = df['Product'].apply(get_purity)
        df = map_metal_color(df, df1)
        df = add_date_columns(df)
        df = duplicate_rows_by_qty(df, clientmaster_df)
        logger.info("Basic transformation complete")
        return df
    except Exception as e:
        logger.error(f'Error in initial_transformation: {e}')
        raise

def determine_stamping(product_code):
    try:
        s = (product_code or "").strip()
        # Plain gold shortcut: if code ends with '00' → LOGO, DH
        if s.endswith("00"):
            return "LOGO, DH"

        first_two = s[:2].upper()
        last_two = s[-2:]
        middle_digits = s[2:6]

        quality_mapping = {
            '04': 'VS-GH', '34': 'VS-GH',
            '09': 'I2-GH', '29': 'I2-GH',
            '01': 'VVS1-GH', '31': 'VVS1-GH',
            '08': 'VVS-EF', '28': 'VVS-EF',
            '22': 'SI2-IJ', '52': 'SI2-IJ',
            '05': 'VS-EF', '35': 'VS-EF',
            '10': 'I1-JKL', '21': 'I1-JKL',
            '02': 'SI2-GH', '32': 'SI2-GH',
        }
        mapped_quality = quality_mapping.get(last_two, 'UNKNOWN')

        if first_two in ['EL', 'EH']:
            stamping = f'LOGO, 18K, DH, {mapped_quality}, INDIA'
        elif first_two in ['UH', 'UL']:
            stamping = f'LOGO, 18K, INDIA, DH, {mapped_quality}'
        elif first_two in ['51']:
            stamping = 'LOGO, DH'
        else:
            stamping = f'LOGO, DH, {mapped_quality}'

        if middle_digits in ['3822', '2821', '2822', '3824', '3823']:
            return f'MIA {stamping}'
        return stamping
    except Exception as e:
        logger.error(f"determine_stamping error for {product_code}: {e}")
        return None


def get_purity(product_code):
    try:
        purity_mapping = {
            '50': 'GA18', '55': 'GA14', '59': 'GA18', 'UL': 'GA18', 'UP': 'GA22',
            'UH': 'GA14', 'EL': 'GA18', 'UT': 'PT950', 'UZ': 'COIN', '51': 'GT22K'
        }
        key = product_code[:2].upper()
        return purity_mapping.get(key, 'UNKNOWN')
    except Exception as e:
        logger.error(f'get_purity error for {product_code}: {e}')
        raise

def map_metal_color(df, df1):
    try:
        df1_unique = df1.drop_duplicates(subset=['Batch Number'])
        df1_unique = df1_unique[['DIA DVR', 'Prod Metal Color', 'Product Code', 'Batch Number']]
        df1_unique = df1_unique.rename(columns={'Batch Number': 'BatchbomLineid'})

        df = df.merge(df1_unique, left_on='LineId', right_on='BatchbomLineid', how='left')
        df['DIA DVR'] = df['DIA DVR'].fillna(0)
        df['Prod Metal Color'] = df['Prod Metal Color'].replace({'YEL-ROS': 'ROS', 'YEL-WHI': 'YW'})
        df = df.rename(columns={'Prod Metal Color': 'METALCOLOR', 'DIA DVR': 'TitanDVRNO'})
        return df
    except Exception as e:
        logger.error(f'Error mapping metal color: {e}')
        raise

def handle_bangle_qty_exception(df, clientmaster_df):
    try:
        qty_condition = df["Qty"] > 1
        if qty_condition.any():
            exception_condition = (df["Product"].str[6] == "V") & qty_condition
            if exception_condition.any():
                df.loc[exception_condition, "Mapped Style"] = df.loc[exception_condition, "Product"].str[2:9]
                mapped_condition = (
                    df.loc[exception_condition, "Mapped Style"].isin(
                        clientmaster_df.loc[clientmaster_df["Remark"] == "MAGNET", "Client Style No"]
                    )
                )
                df.loc[exception_condition & mapped_condition, "Qty"] = 1
        return df
    except Exception as e:
        logger.error(f"handle_bangle_qty_exception error: {e}")
        raise

def modify_batch_no_finding(req_no, batch_no):
    try:
        if len(req_no) >= 7 and req_no[6] in ['T', '0']:
            if len(batch_no) >= 7:
                if batch_no[6] in ['Y', 'G'] and len(batch_no) >= 11:
                    return batch_no[:10] + 'A' + batch_no[11:]
                elif len(batch_no) >= 10:
                    return batch_no[:9] + 'A' + batch_no[10:]
        return batch_no
    except Exception as e:
        logger.error(f"modify_batch_no_finding error: {e}")
        return batch_no

def process_finding_set(df):
    try:
        df_copy = df.copy()
        df_copy['BatchNo'] = df_copy.apply(
            lambda row: modify_batch_no_finding(row['ReqNo'], row['BatchNo']), axis=1
        )
        return df_copy
    except Exception as e:
        logger.error(f"process_finding_set error: {e}")
        return df

# def txt_to_excel(uploaded_file):
#     """
#     Convert a pipe-delimited text file to an in-memory Excel file.
#     Skips the first 2 lines and uses the 3rd line as headers.

#     Args:
#         uploaded_file: Streamlit UploadedFile object (.txt file)

#     Returns:
#         BytesIO object that mimics an Excel file
#         or None if conversion fails
#     """
#     try:
#         df = pd.read_csv(
#             uploaded_file,
#             sep="|",
#             skiprows=2,
#             engine="python"
#         )

#         # Save to Excel in memory
#         output = BytesIO()
#         df.to_excel(output, index=False, engine="xlsxwriter")
#         output.seek(0)  # reset pointer so pd.read_excel can read it

#         return output

#     except Exception:
#         st.error("❌ Upload Excel file instead")
#         return None


def txt_to_excel(uploaded_file):
    """
    Convert a pipe-delimited text file to Excel format.
    Skips the first 2 lines and uses the 3rd line as headers.

    Args:
        uploaded_file: Streamlit UploadedFile object (.txt file)

    Returns:
        tuple: (DataFrame, BytesIO excel_bytes, filename)
    """
    try:
        # Read file as text buffer
        df = pd.read_csv(
            uploaded_file,
            sep="|",
            skiprows=2,   # skips first 2 lines
            engine="python"
        )

        # Save to Excel in memory
        output = BytesIO()
        df.to_excel(output, index=False, engine="xlsxwriter")
        output.seek(0)

        return df

    except Exception as e:
        st.error("❌ Upload Excel file instead")
        return None