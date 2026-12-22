# MaintenanceCalendarEvent

One maintenance occurrence on the dashboard calendar (V13.3).  ``id`` is the underlying window row's id — virtual occurrences of a recurring template (computed on the fly when the worker has not materialized them yet) all carry the template's id. ``occurrence_start`` is the key events are deduped and sorted by; ``starts_at``/``ends_at`` are the occurrence's actual bounds.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | 
**id** | **int** |  | 
**is_recurring** | **bool** |  | 
**monitor_id** | **int** |  | 
**monitor_name** | **str** |  | 
**occurrence_start** | **datetime** |  | 
**starts_at** | **datetime** |  | 
**status** | **str** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.maintenance_calendar_event import MaintenanceCalendarEvent

# TODO update the JSON string below
json = "{}"
# create an instance of MaintenanceCalendarEvent from a JSON string
maintenance_calendar_event_instance = MaintenanceCalendarEvent.from_json(json)
# print the JSON string representation of the object
print(MaintenanceCalendarEvent.to_json())

# convert the object into a dict
maintenance_calendar_event_dict = maintenance_calendar_event_instance.to_dict()
# create an instance of MaintenanceCalendarEvent from a dict
maintenance_calendar_event_from_dict = MaintenanceCalendarEvent.from_dict(maintenance_calendar_event_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


