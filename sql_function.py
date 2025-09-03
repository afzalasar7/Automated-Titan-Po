import os
import pandas as pd
import pymssql
import logging

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

def fetch_client_data(client_name: str,
                      server: str = None,
                      database: str = None,
                      username: str = None,
                      password: str = None):
    """
    Returns three DataFrames:
      - clientmaster_df (aka 'df' in original code)
      - gcmax_df (with column 'Sku')
      - noosebuffer_df (with 'SKU', 'Bifurcation')
    """
    server = server or os.environ.get('AURA_DB_SERVER', '127.0.0.1')
    database = database or os.environ.get("AURA_DB_NAME", "AURESJEP")
    username = username or os.environ.get("AURA_DB_USER", "")
    password = password or os.environ.get("AURA_DB_PASSWORD", "")

    conn = None
    try:
        conn = pymssql.connect(server=server, user=username, password=password, database=database)
        logger.info("SQL connection successful")

        cursor = conn.cursor()
        cursor.execute("SELECT @@version;")
        row = cursor.fetchone()
        if row and row[0]:
            logger.info(f"SQL Server version: {row[0]}")

        query_client = f"""
            Select 
                IsNull(IsComplete , '') As IsComplete , IsNull(StyleId , '') As StyleId , IsNull(SKUNo , '') As SKUNo , IsNull(ImageName , '') As ImageName , IsNull(ImageExt , '') As ImageExt
                , IsNull(GrpName , '') As GrpName , IsNull(StyleCode , '') As StyleCode , IsNull(StyleDate , '') As StyleDate
                , IsNull(BaseCollectionName , '') As BaseCollectionName , IsNull(BaseCollectionCode , '') As BaseCollectionCode 
                , IsNull(Restricted , '') As Restricted , IsNull(CustomerId , '') As  CustomerId , IsNull(LegalName , '') As  LegalName
                , IsNull(PartyName , '') As PartyName , IsNull(PartyCode , '') As PartyCode
                , IsNull(BaseMetal , '') As BaseMetal , IsNull(BaseStone , '') As BaseStone , IsNull(ItemSize , '') As ItemSize
                , IsNull(StampingInstruction , '') As StampingInstruction , IsNull(CustomerProductionInstruction , '') As CustomerProductionInstruction
                , IsNull(DesignProductionInstruction , '') As DesignProductionInstruction
                , IsNull(ClientDiamondPcs , 0) As ClientDiamondPcs , IsNull(ClientDiamondWt , 0) As ClientDiamondWt
                , IsNull(ColorstonePcs , 0) As ColorstonePcs , IsNull(ColorStoneWt , 0) As ColorStoneWt
                , IsNull(CZPcs , 0) As CZPcs , IsNull(CZWt , 0) As CZWt
                , IsNull(DiamondPcs , 0) As DiamondPcs , IsNull(DiamondWt , 0) As DiamondWt
                , IsNull(NetWt , 0) As NetWt , IsNull(NetWtBase , 0) As NetWtBase , IsNull(NetWtNotBase , 0) As NetWtNotBase , IsNull(GrossWt , 0) As GrossWt
                , IsNull(MakeType , '') As MakeType , IsNull(Manufacturer , '') As Manufacturer
            From (
                Select sm.IsComplete , sm.StyleId , sm.StyleCode as SKUNo
                , sm.ImageName , sm.ImageExt , mp.GrpName , s.StyleCode , sm.StyleDate As StyleDate
                , IsNull((Select Coll.DesgName From [AURESJEP].[dbo].DesignMst As Coll With(Nolock) Where Coll.DesgNo=smsum.BaseDesgNo) , '') As BaseCollectionName
                , IsNull((Select Coll.DesgCode From [AURESJEP].[dbo].DesignMst As Coll With(Nolock) Where Coll.DesgNo=smsum.BaseDesgNo) , '') As BaseCollectionCode
                , sm.Restricted , sm.CustomerId 
                , (Case When pm.LegalName <> '' Then  pm.LegalName Else pm.FirmName End ) As LegalName 
                , (Case When 0=1 Then pm.PartyCode Else pm.FirmName End) As PartyName , pm.PartyCode
                , (Select dIv.ItemCode From [AURESJEP].[dbo].spm_itemView As dIv Where dIv.ItemId=smsum.BaseMetalId) BaseMetal
                , (Select dIv.ItemCode From [AURESJEP].[dbo].spm_itemView As dIv Where dIv.ItemId=smsum.BaseStoneId) BaseStone
                , (Select cm.CommonMasterCode From [AURESJEP].[dbo].Spm_CommonMaster as Cm With (Nolock) 
                   where Cm.CommonMasterId=sm.ItemSizeId) as ItemSize
                , sm.StampingInstruction , sm.CustomerProductionInstruction , sm.DesignProductionInstruction
                , IsNull(smSum.TotCDiaPc , 0) As ClientDiamondPcs , IsNull(smSum.TotCDiaWt , 0) As ClientDiamondWt
                , IsNull(SmSum.TotImiPc , 0) As ColorstonePcs , IsNull(SmSum.TotImiwt , 0) As ColorStoneWt
                , IsNull(SmSum.TotCzPc , 0) As CZPcs , IsNull(SmSum.TotCzWt , 0) As CZWt
                , IsNull(SmSum.TotDiaPc , 0) As DiamondPcs , IsNull(SmSum.TotDiaWt , 0) As DiamondWt
                , SmSum.NetWt+SmSum.NetWtNotBase As NetWt , smSum.NetWt As NetWtBase , smSum.NetWtNotBase As NetWtNotBase , IsNull(SmSum.GrossWt , 0) As GrossWt
                , IsNull((Select Mtm.MakeTypeName From [AURESJEP].[dbo].MakeTypeMst As Mtm With(Nolock) Where Mtm.MakeTypeNo=Sm.MakeTypeNo) , '') As MakeType
                , IsNull((Select Case When 0 = 1 Then Pm.PartyCode Else Pm.FirmName End From [AURESJEP].[dbo].PartyMst As Pm With (Nolock) 
                   Where Pm.PartyNo=Sm.CompanyId) , '') As Manufacturer
                From [AURESJEP].[dbo].PartyStyleMst sm With (Nolock)
                Inner Join [AURESJEP].[dbo].PartyStyleMstSummary smsum With (Nolock) on smsum.StyleId=sm.StyleId 
                Inner Join [AURESJEP].[dbo].StyleMst s With (Nolock) on s.StyleId=sm.ReferenceId 
                Inner Join [AURESJEP].[dbo].MainProduct_View mp With (Nolock) on sm.GrpNo=mp.GrpNo 
                Inner Join [AURESJEP].[dbo].PartyMst pm With (Nolock) on pm.PartyNo=sm.CustomerId 
                Where sm.StyleId <> '' 
            ) An 
            Where StyleId <> '' 
            Order By LegalName , GrpName , SKUNo
        """

        # These two live in AuraDb (adjust DB if needed)
        query_gcmax = "Select * From [AuraDb].[dbo].[Tbl_GCMaxDsgList] Order By DsgId"
        query_noose = "Select * From [AuraDb].[dbo].[Tbl_NoosBufferBif] Order By [Bifurcation]"

        df = pd.read_sql(query_client, conn)
        gcmax = pd.read_sql(query_gcmax, conn)
        if "OldSkuNo" in gcmax.columns and "Sku" not in gcmax.columns:
            gcmax.rename(columns={"OldSkuNo": "Sku"}, inplace=True)
        noosebuffer = pd.read_sql(query_noose, conn)

        logger.info(f"Fetched: client={len(df)} gcmax={len(gcmax)} noose={len(noosebuffer)}")
        return df, gcmax, noosebuffer

    except Exception as e:
        logger.error(f"SQL error: {e}")
        raise
    finally:
        try:
            if conn:
                conn.close()
        except:
            pass


# ADD THIS to sql_function.py
def fetch_speed_designs():
    """
    Read list of speed designs from [AuraDb].[dbo].[Tbl_TCLSpeedDesigns].
    Returns a DataFrame with at least a 'ProductCode' column (string, trimmed).
    """
    server = os.environ.get('AURA_DB_SERVER','192.168.5.11') 
    database = os.environ.get("AURA_DB_NAME", "AURESJEP")
    username = os.environ.get("AURA_DB_USER","usread")
    password = os.environ.get("AURA_DB_PASSWORD", "Aura@1234")

    try:
        conn = pymssql.connect(server=server, user=username, password=password, database=database)
        query = "SELECT ProductCode FROM [AuraDb].[dbo].[Tbl_TCLSpeedDesigns] WITH (NOLOCK)"
        df = pd.read_sql(query, conn)
        if 'ProductCode' in df.columns:
            df['ProductCode'] = df['ProductCode'].astype(str).str.strip()
        else:
            df = pd.DataFrame(columns=['ProductCode'])
        logger.info(f"Fetched {len(df)} speed design codes.")
        return df
    except pymssql.Error as e:
        logger.error(f"Error fetching speed designs: {e}")
        return pd.DataFrame(columns=['ProductCode'])
    finally:
        try:
            conn.close()
        except Exception:
            pass
