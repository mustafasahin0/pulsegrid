# StatusUpcomingMaintenance

One upcoming public maintenance window (V13.2).  Used both in the status page payload (``upcoming_maintenance``) and by ``GET /public/status/{slug}/maintenance``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | 
**id** | **int** |  | 
**is_recurring** | **bool** |  | [optional] [default to False]
**monitor_name** | **str** |  | [optional] 
**starts_at** | **datetime** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.status_upcoming_maintenance import StatusUpcomingMaintenance

# TODO update the JSON string below
json = "{}"
# create an instance of StatusUpcomingMaintenance from a JSON string
status_upcoming_maintenance_instance = StatusUpcomingMaintenance.from_json(json)
# print the JSON string representation of the object
print(StatusUpcomingMaintenance.to_json())

# convert the object into a dict
status_upcoming_maintenance_dict = status_upcoming_maintenance_instance.to_dict()
# create an instance of StatusUpcomingMaintenance from a dict
status_upcoming_maintenance_from_dict = StatusUpcomingMaintenance.from_dict(status_upcoming_maintenance_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


