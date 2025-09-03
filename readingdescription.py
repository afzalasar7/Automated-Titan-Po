import re
import pandas as pd

pattern = re.compile(r'\+([VOKFY])(?:[A-Za-z]*)\((\w)')
k_pattern = re.compile(r'\+([K])(?:[A-Za-z]*)?\((\w)?\)|\+K(?:[A-Za-z]*)\b')

def initialize_columns(df):
    df['V_size'] = ''
    df['O_finding'] = ''
    df['F_size'] = ''
    df['Y_size'] = ''
    df['O_present'] = 0
    df['F_present'] = 0
    df['K_present'] = 0
    df['Y_present'] = 0
    df['v_quantity'] = 0
    return df

def process_description(description):
    try:
        matches = pattern.findall(description)
        v_size, v_quantity = '', 0
        o_finding, f_size, y_size = '', '', ''
        presence = {'O': 0, 'F': 0, 'K': 0, 'Y': 0, 'V': 0}

        if matches:
            for letter, bracket_value in matches:
                if letter == 'V':
                    v_size_match = re.search(r'\+V\((\w)/(\d+)\)', description)
                    if v_size_match:
                        v_size = v_size_match.group(1)
                        v_quantity = int(v_size_match.group(2))
                    presence['V'] = 1
                elif letter == 'O':
                    o_finding = bracket_value; presence['O'] = 1
                elif letter == 'F':
                    f_size = bracket_value; presence['F'] = 1
                elif letter == 'Y':
                    y_size = bracket_value; presence['Y'] = 1
            if k_pattern.search(description):
                presence['K'] = 1
        return (v_size, v_quantity, o_finding, f_size, y_size, presence)
    except Exception:
        return ('', 0, '', '', '', {'O': 0, 'F': 0, 'K': 0, 'Y': 0, 'V': 0})

def process_description_general(df):
    df = initialize_columns(df)
    results = df['Description'].apply(process_description)
    df[['V_size', 'v_quantity', 'O_finding', 'F_size', 'Y_size', 'presence']] = pd.DataFrame(results.tolist(), index=df.index)
    presence_df = pd.DataFrame(df['presence'].tolist(), index=df.index)
    for key in ['O', 'F', 'K', 'Y']:
        df[f'{key}_present'] = presence_df[key]
    return df.drop(columns=['presence'])
