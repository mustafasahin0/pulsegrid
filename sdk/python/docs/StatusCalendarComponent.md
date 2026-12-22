# StatusCalendarComponent

One public component (monitor) with its daily uptime calendar.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**days** | [**List[StatusCalendarDay]**](StatusCalendarDay.md) |  | [optional] [default to []]
**is_active** | **bool** |  | 
**monitor_id** | **int** |  | 
**name** | **str** |  | 
**uptime_percent** | **float** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.status_calendar_component import StatusCalendarComponent

# TODO update the JSON string below
json = "{}"
# create an instance of StatusCalendarComponent from a JSON string
status_calendar_component_instance = StatusCalendarComponent.from_json(json)
# print the JSON string representation of the object
print(StatusCalendarComponent.to_json())

# convert the object into a dict
status_calendar_component_dict = status_calendar_component_instance.to_dict()
# create an instance of StatusCalendarComponent from a dict
status_calendar_component_from_dict = StatusCalendarComponent.from_dict(status_calendar_component_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


