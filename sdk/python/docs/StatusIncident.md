# StatusIncident

One incident on the main public status page.  ``monitor_id``/``monitor_name`` are null for heartbeat incidents (V4.1), which carry a heartbeat instead — ``heartbeat_name`` then holds the resolved display name (null only if the heartbeat row is gone or the incident carries neither source id). Mirrors ``StatusArchiveIncident``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**heartbeat_name** | **str** |  | [optional] 
**id** | **int** |  | 
**monitor_id** | **int** |  | [optional] 
**monitor_name** | **str** |  | [optional] 
**resolved_at** | **datetime** |  | [optional] 
**severity** | **str** |  | 
**started_at** | **datetime** |  | 
**status** | **str** |  | 
**title** | **str** |  | 
**updates** | [**List[StatusIncidentUpdate]**](StatusIncidentUpdate.md) |  | [optional] [default to []]

## Example

```python
from pulsegrid_sdk.models.status_incident import StatusIncident

# TODO update the JSON string below
json = "{}"
# create an instance of StatusIncident from a JSON string
status_incident_instance = StatusIncident.from_json(json)
# print the JSON string representation of the object
print(StatusIncident.to_json())

# convert the object into a dict
status_incident_dict = status_incident_instance.to_dict()
# create an instance of StatusIncident from a dict
status_incident_from_dict = StatusIncident.from_dict(status_incident_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


