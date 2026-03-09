import requests
import json
import re

api_key = "x-api-key=7367b4655ad84000bed1303670"
header = "https://api.checkwx.com/"


def get_station_name(icao):
  url = header + "station/" + icao + "?" + api_key
  response = requests.request("GET", url)
  if response.status_code != 200:
    print(response)
    return("")
  else:
    dict = json.loads(response.text)
    data = dict['data']
    return(data[0]["name"])
  
def get_metar(icao):
  url = header + "metar/" + icao + "/decoded?" + api_key
  response = requests.request("GET", url)
  if response.status_code != 200:
    print(response)
    return("")
  else:
    dict = json.loads(response.text)
    metar = dict['data']
    return(metar)
    
def get_runways(icao):
  # Using the suggested domain atis.info for Digital ATIS (D-ATIS)
  url = f"https://atis.info/api/{icao.upper()}"
  headers = {"User-Agent": "Mozilla/5.0"}
  try:
    response = requests.get(url, headers=headers, timeout=5)
    if response.status_code == 200:
      data = response.json()
      if data and isinstance(data, list):
        # Extract ATIS text which usually contains the runways in use
        atis_texts = [item.get('datis', '') for item in data if 'datis' in item]
        full_text = " | ".join(atis_texts) if atis_texts else "D-ATIS text not found"

        # Debug print for the unparsed string as requested
        #print(f"\nDEBUG: Raw ATIS text for {icao.upper()}:\n{full_text}\n")

        # Extract ATIS letter identifier (e.g., INFO V)
        info_matches = re.findall(r'INFO\s+([A-Z])\b', full_text)
        unique_info = []
        for m in info_matches:
            if m not in unique_info: unique_info.append(m)
        atis_id = ", ".join(unique_info) if unique_info else "N/A"

        # Regex for runway identifiers: 1-2 digits optionally followed by L, R, or C
        runway_id = r'\d{1,2}[LRC]?'
        # Optional prefix for runways (added RY for KLAX)
        runway_prefix = r'(?:RUNWAY\s*|RWYS\s*|RWY\s*|RY\s*|RYS\s*)'
        # A full runway reference: optional prefix + ID
        full_runway_ref = rf'{runway_prefix}?{runway_id}'
        # Pattern for a list of runways
        runway_list_pattern = rf'{full_runway_ref}(?:(?:\s*(?:AND|OR|&|,)\s*|[\s,]+){full_runway_ref})*'

        # Expanded bridge words to handle complex LAX/Denver phrasing
        bridge_words = r'(?:ARE|BEING|CONDUCTED|TO|PARALLEL|IN|USE|FOR|RWY|RWYS|RY|RYS|RUNWAY|RUNWAYS|EXPECT|SIMULTANEOUS|VISUAL|ILS|RNAV|APPROACHES|LANDING|DEPARTURES|DEPARTING|AND|OR|THE|PRIMARY|NORTH|SOUTH|EAST|WEST|ALL|OF|INFORMATION|OFFSET|S|RNP|APCHS|APCH)'

        def extract_runways(keywords):
            # Match keywords followed by any combination of bridge words and whitespace/punctuation
            pattern = rf'(?:{keywords})[\s\.,]+(?:(?:{bridge_words})[\s\.,]*)*({runway_list_pattern})'
            matches = re.findall(pattern, full_text, re.IGNORECASE)

            all_found = []
            for match_text in matches:
                all_found.extend(re.findall(runway_id, match_text))

            seen = set()
            return [x for x in all_found if not (x in seen or seen.add(x))]

        dep_list = extract_runways('DEP|DEPG|DEPARTURES|DEPARTING|DEPARTURE')
        arr_list = extract_runways('ARR|ARRG|APPROACHES?|LANDING|ILS|VIS|RNAV|VA|APCHS?|VISUAL|EXPECT|RNP')

        parsed_parts = []
        if dep_list: parsed_parts.append(f"Dep: {', '.join(dep_list)}")
        if arr_list: parsed_parts.append(f"Arr: {', '.join(arr_list)}")

        runways_str = " | ".join(parsed_parts) if parsed_parts else full_text
        return atis_id, runways_str

      return "N/A", "D-ATIS not available for this airport"
    else:
      return "N/A", f"Service unavailable (Status: {response.status_code})"
  except Exception as e:
    return "N/A", f"Error fetching ATIS: {str(e)}"

    def extract_runways(keywords):
         # Match keywords followed by any combination of bridge words and whitespace/punctuation
        pattern = rf'(?:{keywords})[\s\.,]+(?:(?:{bridge_words})[\s\.,]*)*({runway_list_pattern})'
        matches = re.findall(pattern, full_text, re.IGNORECASE)

        all_found = []
        for match_text in matches:
             all_found.extend(re.findall(runway_id, match_text))

        seen = set()
        return [x for x in all_found if not (x in seen or seen.add(x))]

        dep_list = extract_runways('DEP|DEPG|DEPARTURES|DEPARTING|DEPARTURE')
        arr_list = extract_runways('ARR|ARRG|APPROACHES?|LANDING|ILS|VIS|RNAV|VA|APCHS?|VISUAL|EXPECT|RNP')

        parsed_parts = []
        if dep_list: parsed_parts.append(f"Dep: {', '.join(dep_list)}")
        if arr_list: parsed_parts.append(f"Arr: {', '.join(arr_list)}")

        runways_str = " | ".join(parsed_parts) if parsed_parts else full_text
        return atis_id, runways_str

        return "N/A", "D-ATIS not available for this airport"
    
while True:
    icao_input = input("Enter airport ICAO code (or 'exit' to quit): ").strip()
    if icao_input.lower() == 'exit':
        print("Exiting weather report generator.")
        break

    # Retrieve data
    station_name = get_station_name(icao_input)
    decoded_metar_data = get_metar(icao_input)
    atis_info, runways_in_use = get_runways(icao_input)

    # Debugging step requested by user
    #print(f"DEBUG: runways_in_use retrieved: '{runways_in_use}'")

    if not decoded_metar_data:
        print(f"Could not retrieve METAR data for {icao_input}. Please check the code and try again.")
        continue

    # Access the first dictionary in the decoded METAR data
    metar_entry = decoded_metar_data[0]

    # Extract individual weather fields safely using .get()
    obs_time = metar_entry.get('observed')
    flight_category = metar_entry.get('flight_category')
      
    # Wind details
    wind_info = metar_entry.get('wind', {})
    wind_dir = wind_info.get('degrees')
    wind_speed = wind_info.get('speed_kts')
    gust_speed = wind_info.get('gust_kts')

    # Visibility
    visibility_mi = metar_entry.get('visibility', {}).get('miles')

    # Cloud layers
    cloud_list = []
    for layer in metar_entry.get('clouds', []):
        cloud_list.append(f"{layer.get('text')} at {layer.get('base_feet_agl')}ft")
    formatted_clouds = ", ".join(cloud_list) if cloud_list else "Clear"

    # Temperature and Dewpoint
    temp_c = metar_entry.get('temperature', {}).get('celsius')
    dew_c = metar_entry.get('dewpoint', {}).get('celsius')

    # Altimeter
    altimeter_hg = metar_entry.get('barometer', {}).get('hg')

    # Construct and print the report
    weather_report = f"""\nWeather Report for {station_name if station_name else icao_input.upper()}
--------------------------------------------------
Time:           {obs_time}
Flight Cat:     {flight_category}
Wind:           {wind_dir}° at {wind_speed} kts (Gusts: {gust_speed} kts)
Visibility:     {visibility_mi} miles
Clouds:         {formatted_clouds}
Temperature:    {temp_c}°C
Dewpoint:       {dew_c}°C
Altimeter:      {altimeter_hg} inHg
ATIS INFO:      {atis_info}
Runways in use: {runways_in_use}
--------------------------------------------------\n"""
    print(weather_report)  