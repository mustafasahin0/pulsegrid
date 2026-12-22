# IncidentCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**monitor_id** | **int** |  | 
**severity** | **str** |  | [optional] [default to 'major']
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_create_request import IncidentCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentCreateRequest from a JSON string
incident_create_request_instance = IncidentCreateRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentCreateRequest.to_json())

# convert the object into a dict
incident_create_request_dict = incident_create_request_instance.to_dict()
# create an instance of IncidentCreateRequest from a dict
incident_create_request_from_dict = IncidentCreateRequest.from_dict(incident_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


