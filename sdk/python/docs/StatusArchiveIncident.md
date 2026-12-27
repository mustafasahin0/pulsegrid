# StatusArchiveIncident


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**id** | **int** |  | 
**monitor_id** | **int** |  | [optional] 
**monitor_name** | **str** |  | [optional] 
**resolved_at** | **datetime** |  | [optional] 
**severity** | **str** |  | 
**started_at** | **datetime** |  | 
**status** | **str** |  | 
**title** | **str** |  | 
**updates** | [**List[StatusIncidentUpdate]**](StatusIncidentUpdate.md) |  | 

## Example

```python
from pulsegrid_sdk.models.status_archive_incident import StatusArchiveIncident

# TODO update the JSON string below
json = "{}"
# create an instance of StatusArchiveIncident from a JSON string
status_archive_incident_instance = StatusArchiveIncident.from_json(json)
# print the JSON string representation of the object
print(StatusArchiveIncident.to_json())

# convert the object into a dict
status_archive_incident_dict = status_archive_incident_instance.to_dict()
# create an instance of StatusArchiveIncident from a dict
status_archive_incident_from_dict = StatusArchiveIncident.from_dict(status_archive_incident_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


