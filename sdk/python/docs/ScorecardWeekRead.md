# ScorecardWeekRead

One 7-day bucket inside a scorecard (oldest -> newest order).  A week with no checks and no incidents is \"no data\": every computed field is None while the counts stay at 0, so the weeks array always has exactly ``weeks`` entries and the sparkline can show the gap.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**checks_down** | **int** |  | 
**checks_total** | **int** |  | 
**error_budget_remaining_pct** | **float** |  | 
**grade** | **str** |  | 
**incident_count** | **int** |  | 
**mttr_minutes** | **float** |  | 
**score** | **float** |  | 
**uptime_pct** | **float** |  | 
**week_end** | **datetime** |  | 
**week_start** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.scorecard_week_read import ScorecardWeekRead

# TODO update the JSON string below
json = "{}"
# create an instance of ScorecardWeekRead from a JSON string
scorecard_week_read_instance = ScorecardWeekRead.from_json(json)
# print the JSON string representation of the object
print(ScorecardWeekRead.to_json())

# convert the object into a dict
scorecard_week_read_dict = scorecard_week_read_instance.to_dict()
# create an instance of ScorecardWeekRead from a dict
scorecard_week_read_from_dict = ScorecardWeekRead.from_dict(scorecard_week_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


