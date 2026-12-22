# IncidentUpdateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**is_public** | **bool** |  | [optional] [default to True]
**message** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_update_request import IncidentUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentUpdateRequest from a JSON string
incident_update_request_instance = IncidentUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentUpdateRequest.to_json())

# convert the object into a dict
incident_update_request_dict = incident_update_request_instance.to_dict()
# create an instance of IncidentUpdateRequest from a dict
incident_update_request_from_dict = IncidentUpdateRequest.from_dict(incident_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


