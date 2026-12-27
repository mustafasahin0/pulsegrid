# SyntheticRunRow


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**error_message** | **str** |  | [optional] 
**id** | **int** |  | 
**ran_at** | **datetime** |  | 
**status** | **str** |  | 
**step_results_json** | **str** |  | 
**total_duration_ms** | **int** |  | 
**workflow_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.synthetic_run_row import SyntheticRunRow

# TODO update the JSON string below
json = "{}"
# create an instance of SyntheticRunRow from a JSON string
synthetic_run_row_instance = SyntheticRunRow.from_json(json)
# print the JSON string representation of the object
print(SyntheticRunRow.to_json())

# convert the object into a dict
synthetic_run_row_dict = synthetic_run_row_instance.to_dict()
# create an instance of SyntheticRunRow from a dict
synthetic_run_row_from_dict = SyntheticRunRow.from_dict(synthetic_run_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


