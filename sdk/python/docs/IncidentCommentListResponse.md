# IncidentCommentListResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**items** | [**List[IncidentCommentRead]**](IncidentCommentRead.md) |  | 
**limit** | **int** |  | 
**offset** | **int** |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_comment_list_response import IncidentCommentListResponse

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentCommentListResponse from a JSON string
incident_comment_list_response_instance = IncidentCommentListResponse.from_json(json)
# print the JSON string representation of the object
print(IncidentCommentListResponse.to_json())

# convert the object into a dict
incident_comment_list_response_dict = incident_comment_list_response_instance.to_dict()
# create an instance of IncidentCommentListResponse from a dict
incident_comment_list_response_from_dict = IncidentCommentListResponse.from_dict(incident_comment_list_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


