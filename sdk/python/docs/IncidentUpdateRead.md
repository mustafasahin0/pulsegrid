# IncidentUpdateRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**incident_id** | **int** |  | 
**is_public** | **bool** |  | 
**message** | **str** |  | 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_update_read import IncidentUpdateRead

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentUpdateRead from a JSON string
incident_update_read_instance = IncidentUpdateRead.from_json(json)
# print the JSON string representation of the object
print(IncidentUpdateRead.to_json())

# convert the object into a dict
incident_update_read_dict = incident_update_read_instance.to_dict()
# create an instance of IncidentUpdateRead from a dict
incident_update_read_from_dict = IncidentUpdateRead.from_dict(incident_update_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


