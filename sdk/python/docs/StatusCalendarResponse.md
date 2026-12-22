# StatusCalendarResponse

GET /public/status/{slug}/calendar — per-day uptime per component.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**brand_color** | **str** |  | [optional] 
**components** | [**List[StatusCalendarComponent]**](StatusCalendarComponent.md) |  | [optional] [default to []]
**days** | **int** |  | 
**generated_at** | **datetime** |  | 
**org_name** | **str** |  | 
**org_slug** | **str** |  | 
**window_end** | **str** |  | 
**window_start** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.status_calendar_response import StatusCalendarResponse

# TODO update the JSON string below
json = "{}"
# create an instance of StatusCalendarResponse from a JSON string
status_calendar_response_instance = StatusCalendarResponse.from_json(json)
# print the JSON string representation of the object
print(StatusCalendarResponse.to_json())

# convert the object into a dict
status_calendar_response_dict = status_calendar_response_instance.to_dict()
# create an instance of StatusCalendarResponse from a dict
status_calendar_response_from_dict = StatusCalendarResponse.from_dict(status_calendar_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


