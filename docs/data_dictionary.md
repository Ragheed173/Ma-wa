# Data dictionary — Part 1 to Part 2 contract

All output files are UTF-8. CSV blank fields represent null; JSONL uses JSON null. Dates are ISO `YYYY-MM-DD` strings in JSONL/CSV and should be parsed explicitly in Spark. `String?` and `Integer?` permit null; all other fields are required by the snapshot validator. Integer counts are nonnegative. IDs are unique per dataset, not verified real-world incident IDs.

## demolitions_clean (11 fields)

| Field | Type | Meaning |
|---|---|---|
| incident_id | String | DEM-prefixed content hash |
| source | String | ocha_via_savealmak |
| event_date | Date string | Recorded incident date |
| governorate | String | Source governorate label |
| gps_coordinates | String? | Source GPS text; may be missing |
| structures_count | Integer | Recorded total structures |
| displaced_count | Integer | Recorded displaced persons |
| men_displaced | Integer | Men displaced |
| women_displaced | Integer | Women displaced |
| children_displaced | Integer | Children displaced |
| description | String? | Source incident description |

## protection_clean (10 fields)

| Field | Type | Meaning |
|---|---|---|
| incident_id | String | PRO-prefixed source ID |
| source | String | insecurity_insight |
| source_id | String | Original SiND ID |
| event_date | Date string | Recorded event date |
| region | String | West Bank or East Jerusalem |
| camp_name | String? | Source camp label |
| event_context | String? | Source protection event context |
| destruction_reports | Integer? | Source destruction reporting indicator; negative values converted to null |
| damage_reports | Integer | Source damage reporting indicator |
| is_target_camp | Boolean | Exact match to Jenin Camp, Nur Shams Camp or Tulkarm Camp |

## idmc_clean (23 fields)

| Field | Type | Meaning |
|---|---|---|
| incident_id | String | IDMC-prefixed record ID |
| source | String | idmc |
| source_id | String | Original record ID |
| event_id | String | Source event identifier; may link multiple records |
| event_name | String | Source event label |
| event_date | Date string | Source displacement date |
| start_date | Date string | Displacement start date |
| end_date | Date string | Displacement end date |
| role | String | Recommended figure or Triangulation |
| qualifier | String | Source figure qualifier |
| displacement_figure | Integer | Recorded displacement estimate |
| displacement_type | String | Source displacement classification |
| combined_type | String | Source combined classification |
| location_names | String | Source location names |
| location_accuracy | String | Source location precision classification |
| location_type | String | Source location type |
| latitude | Number | Source latitude, range [-90, 90] |
| longitude | Number | Source longitude, range [-180, 180] |
| description | String | Source description |
| source_names | String | Source attribution field |
| has_camp_mention | Boolean | Location text contains word camp |
| is_target_camp | Boolean | Location text matches target-camp pattern |
| is_recommended | Boolean | role equals Recommended figure |

## ocha_reports_clean (7 fields)

| Field | Type | Meaning |
|---|---|---|
| report_id | String | OCHA-prefixed block ID |
| source | String | ocha_humanitarian_updates |
| report_number | String | Official update number |
| report_date | Date string | Publication date, not incident date |
| source_url | String | Official report URL |
| paragraph_index | Integer | Extractor position within scanned content |
| description | String | Candidate text block, not a labelled match |
