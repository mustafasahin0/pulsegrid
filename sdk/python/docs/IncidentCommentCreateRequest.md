# IncidentCommentCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**body** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_comment_create_request import IncidentCommentCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentCommentCreateRequest from a JSON string
incident_comment_create_request_instance = IncidentCommentCreateRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentCommentCreateRequest.to_json())

# convert the object into a dict
incident_comment_create_request_dict = incident_comment_create_request_instance.to_dict()
# create an instance of IncidentCommentCreateRequest from a dict
incident_comment_create_request_from_dict = IncidentCommentCreateRequest.from_dict(incident_comment_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


