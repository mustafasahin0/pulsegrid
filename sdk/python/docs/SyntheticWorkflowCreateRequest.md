# SyntheticWorkflowCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**interval_seconds** | **int** |  | [optional] [default to 300]
**is_active** | **bool** |  | [optional] [default to True]
**name** | **str** |  | 
**steps** | [**List[WorkflowStep]**](WorkflowStep.md) |  | 

## Example

```python
from pulsegrid_sdk.models.synthetic_workflow_create_request import SyntheticWorkflowCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SyntheticWorkflowCreateRequest from a JSON string
synthetic_workflow_create_request_instance = SyntheticWorkflowCreateRequest.from_json(json)
# print the JSON string representation of the object
print(SyntheticWorkflowCreateRequest.to_json())

# convert the object into a dict
synthetic_workflow_create_request_dict = synthetic_workflow_create_request_instance.to_dict()
# create an instance of SyntheticWorkflowCreateRequest from a dict
synthetic_workflow_create_request_from_dict = SyntheticWorkflowCreateRequest.from_dict(synthetic_workflow_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


