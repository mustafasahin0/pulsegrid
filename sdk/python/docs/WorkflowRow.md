# WorkflowRow


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**interval_seconds** | **int** |  | 
**is_active** | **bool** |  | 
**last_duration_ms** | **int** |  | [optional] 
**last_run_at** | **datetime** |  | [optional] 
**last_status** | **str** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**steps_json** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.workflow_row import WorkflowRow

# TODO update the JSON string below
json = "{}"
# create an instance of WorkflowRow from a JSON string
workflow_row_instance = WorkflowRow.from_json(json)
# print the JSON string representation of the object
print(WorkflowRow.to_json())

# convert the object into a dict
workflow_row_dict = workflow_row_instance.to_dict()
# create an instance of WorkflowRow from a dict
workflow_row_from_dict = WorkflowRow.from_dict(workflow_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


