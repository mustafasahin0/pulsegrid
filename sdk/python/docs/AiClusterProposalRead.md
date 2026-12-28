# AiClusterProposalRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**clusters** | **object** |  | 
**created_at** | **datetime** |  | 
**created_by** | **int** |  | [optional] 
**expires_at** | **datetime** |  | 
**fallback** | **bool** |  | 
**fallback_reason** | **str** |  | [optional] 
**id** | **int** |  | 
**org_id** | **int** |  | 
**status** | **str** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.ai_cluster_proposal_read import AiClusterProposalRead

# TODO update the JSON string below
json = "{}"
# create an instance of AiClusterProposalRead from a JSON string
ai_cluster_proposal_read_instance = AiClusterProposalRead.from_json(json)
# print the JSON string representation of the object
print(AiClusterProposalRead.to_json())

# convert the object into a dict
ai_cluster_proposal_read_dict = ai_cluster_proposal_read_instance.to_dict()
# create an instance of AiClusterProposalRead from a dict
ai_cluster_proposal_read_from_dict = AiClusterProposalRead.from_dict(ai_cluster_proposal_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


