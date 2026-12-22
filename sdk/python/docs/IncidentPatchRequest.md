# IncidentPatchRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**severity** | **str** |  | [optional] 
**status** | **str** |  | [optional] 
**title** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.incident_patch_request import IncidentPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentPatchRequest from a JSON string
incident_patch_request_instance = IncidentPatchRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentPatchRequest.to_json())

# convert the object into a dict
incident_patch_request_dict = incident_patch_request_instance.to_dict()
# create an instance of IncidentPatchRequest from a dict
incident_patch_request_from_dict = IncidentPatchRequest.from_dict(incident_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


