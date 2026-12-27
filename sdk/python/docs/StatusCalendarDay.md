# StatusCalendarDay


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**checks** | **int** |  | 
**var_date** | **str** |  | 
**downs** | **int** |  | 
**status** | **str** |  | 
**uptime_percent** | **float** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.status_calendar_day import StatusCalendarDay

# TODO update the JSON string below
json = "{}"
# create an instance of StatusCalendarDay from a JSON string
status_calendar_day_instance = StatusCalendarDay.from_json(json)
# print the JSON string representation of the object
print(StatusCalendarDay.to_json())

# convert the object into a dict
status_calendar_day_dict = status_calendar_day_instance.to_dict()
# create an instance of StatusCalendarDay from a dict
status_calendar_day_from_dict = StatusCalendarDay.from_dict(status_calendar_day_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


