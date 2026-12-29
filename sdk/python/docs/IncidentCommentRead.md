# IncidentCommentRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**author_email** | **str** |  | [optional] 
**author_id** | **int** |  | [optional] 
**author_name** | **str** |  | 
**body** | **str** |  | 
**created_at** | **datetime** |  | 
**edited_at** | **datetime** |  | [optional] 
**id** | **int** |  | 
**incident_id** | **int** |  | 
**is_deleted** | **bool** |  | 
**mentioned_user_ids** | **List[int]** |  | 
**org_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_comment_read import IncidentCommentRead

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentCommentRead from a JSON string
incident_comment_read_instance = IncidentCommentRead.from_json(json)
# print the JSON string representation of the object
print(IncidentCommentRead.to_json())

# convert the object into a dict
incident_comment_read_dict = incident_comment_read_instance.to_dict()
# create an instance of IncidentCommentRead from a dict
incident_comment_read_from_dict = IncidentCommentRead.from_dict(incident_comment_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


