# IncidentRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**acknowledged_at** | **datetime** |  | [optional] 
**acknowledged_by** | **int** |  | [optional] 
**created_at** | **datetime** |  | 
**fingerprint** | **str** |  | [optional] 
**heartbeat_id** | **int** |  | [optional] 
**id** | **int** |  | 
**monitor_id** | **int** |  | 
**org_id** | **int** |  | 
**resolved_at** | **datetime** |  | 
**severity** | **str** |  | 
**started_at** | **datetime** |  | 
**status** | **str** |  | 
**suppressed_by_dependency** | **bool** |  | [optional] 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_read import IncidentRead

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentRead from a JSON string
incident_read_instance = IncidentRead.from_json(json)
# print the JSON string representation of the object
print(IncidentRead.to_json())

# convert the object into a dict
incident_read_dict = incident_read_instance.to_dict()
# create an instance of IncidentRead from a dict
incident_read_from_dict = IncidentRead.from_dict(incident_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


