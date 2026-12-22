# IncidentCommentPatchRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**body** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_comment_patch_request import IncidentCommentPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentCommentPatchRequest from a JSON string
incident_comment_patch_request_instance = IncidentCommentPatchRequest.from_json(json)
# print the JSON string representation of the object
print(IncidentCommentPatchRequest.to_json())

# convert the object into a dict
incident_comment_patch_request_dict = incident_comment_patch_request_instance.to_dict()
# create an instance of IncidentCommentPatchRequest from a dict
incident_comment_patch_request_from_dict = IncidentCommentPatchRequest.from_dict(incident_comment_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


