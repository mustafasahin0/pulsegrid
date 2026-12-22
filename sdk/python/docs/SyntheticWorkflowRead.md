# SyntheticWorkflowRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**interval_seconds** | **int** |  | 
**is_active** | **bool** |  | 
**last_duration_ms** | **int** |  | 
**last_run_at** | **datetime** |  | 
**last_status** | **str** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**steps** | [**List[WorkflowStep]**](WorkflowStep.md) |  | [optional] [default to []]

## Example

```python
from pulsegrid_sdk.models.synthetic_workflow_read import SyntheticWorkflowRead

# TODO update the JSON string below
json = "{}"
# create an instance of SyntheticWorkflowRead from a JSON string
synthetic_workflow_read_instance = SyntheticWorkflowRead.from_json(json)
# print the JSON string representation of the object
print(SyntheticWorkflowRead.to_json())

# convert the object into a dict
synthetic_workflow_read_dict = synthetic_workflow_read_instance.to_dict()
# create an instance of SyntheticWorkflowRead from a dict
synthetic_workflow_read_from_dict = SyntheticWorkflowRead.from_dict(synthetic_workflow_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


