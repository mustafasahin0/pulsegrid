# WorkflowStep

One HTTP request inside a synthetic workflow.  Later steps can reference values extracted by earlier ones through ``{{var}}`` placeholders in ``url``, ``headers``, and ``body``. ``extract_var`` / ``extract_path`` pull a JSON value out of this step's response (dotted path, e.g. ``data.token`` or ``items.0.id``); ``assert_contains`` requires a substring in the response body.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assert_contains** | **str** |  | [optional] 
**body** | **str** |  | [optional] 
**expected_status** | **int** |  | [optional] [default to 200]
**extract_path** | **str** |  | [optional] 
**extract_var** | **str** |  | [optional] 
**headers** | **Dict[str, str]** |  | [optional] 
**method** | **str** |  | [optional] [default to 'GET']
**name** | **str** |  | 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.workflow_step import WorkflowStep

# TODO update the JSON string below
json = "{}"
# create an instance of WorkflowStep from a JSON string
workflow_step_instance = WorkflowStep.from_json(json)
# print the JSON string representation of the object
print(WorkflowStep.to_json())

# convert the object into a dict
workflow_step_dict = workflow_step_instance.to_dict()
# create an instance of WorkflowStep from a dict
workflow_step_from_dict = WorkflowStep.from_dict(workflow_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


