# OnCallCalendarTokenRead

Mint-or-return result for a schedule's public .ics feed (V15.4).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**feed_path** | **str** |  | 
**schedule_id** | **int** |  | 
**token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.on_call_calendar_token_read import OnCallCalendarTokenRead

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallCalendarTokenRead from a JSON string
on_call_calendar_token_read_instance = OnCallCalendarTokenRead.from_json(json)
# print the JSON string representation of the object
print(OnCallCalendarTokenRead.to_json())

# convert the object into a dict
on_call_calendar_token_read_dict = on_call_calendar_token_read_instance.to_dict()
# create an instance of OnCallCalendarTokenRead from a dict
on_call_calendar_token_read_from_dict = OnCallCalendarTokenRead.from_dict(on_call_calendar_token_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


