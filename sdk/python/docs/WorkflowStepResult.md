# WorkflowStepResult

Outcome of one step within a SyntheticRun (parsed from step JSON).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**duration_ms** | **int** |  | 
**error** | **str** |  | [optional] 
**name** | **str** |  | 
**status** | **str** |  | 
**status_code** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.workflow_step_result import WorkflowStepResult

# TODO update the JSON string below
json = "{}"
# create an instance of WorkflowStepResult from a JSON string
workflow_step_result_instance = WorkflowStepResult.from_json(json)
# print the JSON string representation of the object
print(WorkflowStepResult.to_json())

# convert the object into a dict
workflow_step_result_dict = workflow_step_result_instance.to_dict()
# create an instance of WorkflowStepResult from a dict
workflow_step_result_from_dict = WorkflowStepResult.from_dict(workflow_step_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


