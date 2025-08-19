import pandas as pd
import requests
from io import BytesIO


def get_erp_dataset_SA2():
    # URL for erp dataset
    url = "https://www.abs.gov.au/statistics/people/population/regional-population/2023-24/32180DS0001_2023-24.xlsx"

    # Request for content
    response = requests.get(url)
    response.raise_for_status()

    # Read as DataFrame for further processing
    df = pd.read_excel(BytesIO(response.content), sheet_name=2, skiprows=6)

    columns_to_keep = ['SA2 code', 'SA2 name', 'no..1', 'km2', 'persons/km2']
    erp = df.loc[:, columns_to_keep].rename(columns={
        'no..1': '2024 no.'
    }).iloc[:-2]
    erp = erp.astype({
        'SA2 code': 'int',
        '2024 no.': 'int'
    })
    erp = erp.astype({
        'SA2 code': 'string',
    })

    # Show head of lines to see if the result is as expected
    print(erp.head())
    print(erp.columns)
    return erp


def get_erp_dataset_LGA():
    # URL for erp dataset
    url = "https://www.abs.gov.au/statistics/people/population/regional-population/2023-24/32180DS0002_2023-24.xlsx"

    # Request for content
    response = requests.get(url)
    response.raise_for_status()

    # Read as DataFrame for further processing
    df = pd.read_excel(BytesIO(response.content), sheet_name=2, skiprows=6)

    columns_to_keep = ['LGA code', 'LGA name (a)', 'no..1', 'km2', 'persons/km2']
    erp = df.loc[:, columns_to_keep].rename(columns={
        'no..1': '2024 no.'
    }).iloc[:-3]
    erp = erp.astype({
        'LGA code': 'int',
        '2024 no.': 'int'
    })
    erp = erp.astype({
        'LGA code': 'string',
    })
    # remove （Vic.) in the fields
    erp['LGA name (a)'] = erp['LGA name (a)'].str.replace(r'\s*\(Vic\.\)', '', regex=True)

    # Show head of lines to see if the result is as expected
    print(erp.head())
    print(erp.columns)
    return erp


def get_crime_dataset():
    # URL for crime dataset
    url = "https://files.crimestatistics.vic.gov.au/2025-03/Data_Tables_LGA_Criminal_Incidents_Year_Ending_December_2024.xlsx"

    # Request for content
    response = requests.get(url)
    response.raise_for_status()

    # Read as DataFrame for further processing
    df = pd.read_excel(BytesIO(response.content), sheet_name='Table 01')

    columns_to_keep = ['Year', 'Local Government Area', 'Incidents Recorded', 'Rate per 100,000 population']
    crime = df.loc[:, columns_to_keep]
    crime = crime[crime['Year'] == 2024]
    crime['Local Government Area'] = crime['Local Government Area'].str.strip()
    # Delete LGA Total lines
    crime = crime[~crime['Local Government Area'].str.strip().str.lower().eq('total')]
    crime['Local Government Area'] = crime['Local Government Area'].str.replace(r'-(?=[A-Z])', ' ', regex=True)

    # Show head of lines to see if the result is as expected
    print(crime.head())
    print(crime.columns)
    return crime


def get_income_dataset():
    # URL: SA2 Income Data
    offset = 0
    df = pd.DataFrame()
    while offset % 1000 == 0:
        url = "https://services-ap1.arcgis.com/ypkPEy1AmwPKGNNv/arcgis/rest/services/SA2_income_DbR_Nov24/FeatureServer/0/query?where=1%3D1&outFields=sa2_code_2021,sa2_name_2021,income_22020&outSR=4326&f=json&returnGeometry=False&resultOffset=" + str(offset)

        # Request for JSON format data
        response = requests.get(url)
        response.raise_for_status()

        # Extract attribute fields (in features -> attributes )
        data = response.json()
        records = [f["attributes"] for f in data["features"]]

        # Convert to DataFrame for further processing
        df_median_income = pd.DataFrame(records)
        df = pd.concat([df, df_median_income], ignore_index=True)
        offset = offset + len(df_median_income)
    df_vic = df[df['sa2_code_2021'].astype(str).str.startswith('2')].rename(columns={
        'sa2_code_2021': 'SA2 code',
        'sa2_name_2021': 'SA2 name',
        'income_22020': 'Median employee income'
    })

    # Show head of lines to see if the result is as expected
    print(df_vic.head())
    print(df_vic.columns)
    return df_vic


def get_education_employment_dataset():
    # URL: SA2 Education and Employment
    offset = 0
    df = pd.DataFrame()
    while offset % 1000 == 0:
        url = "https://services-ap1.arcgis.com/ypkPEy1AmwPKGNNv/arcgis/rest/services/SA2_edu_empl_DbR_Nov24/FeatureServer/0/query?where=1%3D1&outFields=sa2_code_2021,sa2_name_2021,lf_42021,school_22021&outSR=4326&f=json&returnGeometry=False&resultOffset=" + str(offset)

        # Request for JSON format data
        response = requests.get(url)
        data = response.json()

        # Extract attribute fields (in features -> attributes )
        records = [feature["attributes"] for feature in data["features"]]

        # Convert to DataFrame for further processing
        partial_df = pd.DataFrame(records)
        df = pd.concat([df, partial_df], ignore_index=True)
        offset = offset + len(partial_df)
    df = df[df['sa2_code_2021'].astype(str).str.startswith('2')].rename(columns={
        'sa2_code_2021': 'SA2 code',
        'sa2_name_2021': 'SA2 name',
        'lf_42021': 'unemployment rate',
        'school_22021': 'adult_qual_pct'
    })

    # Show head of lines to see if the result is as expected
    print(df.head())
    print(df.columns)
    return df


if __name__ == "__main__":
    get_erp_dataset_SA2()
    get_erp_dataset_LGA()
    get_crime_dataset()
    get_income_dataset()
    get_education_employment_dataset()
