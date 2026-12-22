# SyntheticWorkflowUpdateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**interval_seconds** | **int** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**name** | **str** |  | [optional] 
**steps** | [**List[WorkflowStep]**](WorkflowStep.md) |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.synthetic_workflow_update_request import SyntheticWorkflowUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SyntheticWorkflowUpdateRequest from a JSON string
synthetic_workflow_update_request_instance = SyntheticWorkflowUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(SyntheticWorkflowUpdateRequest.to_json())

# convert the object into a dict
synthetic_workflow_update_request_dict = synthetic_workflow_update_request_instance.to_dict()
# create an instance of SyntheticWorkflowUpdateRequest from a dict
synthetic_workflow_update_request_from_dict = SyntheticWorkflowUpdateRequest.from_dict(synthetic_workflow_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


