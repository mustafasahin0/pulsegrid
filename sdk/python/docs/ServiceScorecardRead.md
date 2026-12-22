# ServiceScorecardRead

Weekly scorecard for one monitor group (or the Ungrouped bucket).  ``group_id`` is None for the synthetic Ungrouped row; ``color`` is the group's display color (None for Ungrouped). ``current_*`` mirror the newest week; ``trend_delta`` is current - previous week (None when either is missing, e.g. weeks=1 or a no-data previous week).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**color** | **str** |  | 
**current_grade** | **str** |  | 
**current_score** | **float** |  | 
**group_id** | **int** |  | 
**monitor_count** | **int** |  | 
**name** | **str** |  | 
**trend_delta** | **float** |  | 
**weeks** | [**List[ScorecardWeekRead]**](ScorecardWeekRead.md) |  | 

## Example

```python
from pulsegrid_sdk.models.service_scorecard_read import ServiceScorecardRead

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceScorecardRead from a JSON string
service_scorecard_read_instance = ServiceScorecardRead.from_json(json)
# print the JSON string representation of the object
print(ServiceScorecardRead.to_json())

# convert the object into a dict
service_scorecard_read_dict = service_scorecard_read_instance.to_dict()
# create an instance of ServiceScorecardRead from a dict
service_scorecard_read_from_dict = ServiceScorecardRead.from_dict(service_scorecard_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


