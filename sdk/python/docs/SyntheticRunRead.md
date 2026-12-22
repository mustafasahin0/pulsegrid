# SyntheticRunRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**error_message** | **str** |  | 
**id** | **int** |  | 
**ran_at** | **datetime** |  | 
**status** | **str** |  | 
**step_results** | [**List[WorkflowStepResult]**](WorkflowStepResult.md) |  | [optional] [default to []]
**total_duration_ms** | **int** |  | 
**workflow_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.synthetic_run_read import SyntheticRunRead

# TODO update the JSON string below
json = "{}"
# create an instance of SyntheticRunRead from a JSON string
synthetic_run_read_instance = SyntheticRunRead.from_json(json)
# print the JSON string representation of the object
print(SyntheticRunRead.to_json())

# convert the object into a dict
synthetic_run_read_dict = synthetic_run_read_instance.to_dict()
# create an instance of SyntheticRunRead from a dict
synthetic_run_read_from_dict = SyntheticRunRead.from_dict(synthetic_run_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


