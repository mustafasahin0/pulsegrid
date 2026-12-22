# RunbookRead

Runbook as returned by the API (``steps`` reads the model property).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auto_attach** | **bool** |  | 
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | 
**description** | **str** |  | 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**slug** | **str** |  | 
**steps** | [**List[RunbookStep]**](RunbookStep.md) |  | 
**trigger_monitor_id** | **int** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.runbook_read import RunbookRead

# TODO update the JSON string below
json = "{}"
# create an instance of RunbookRead from a JSON string
runbook_read_instance = RunbookRead.from_json(json)
# print the JSON string representation of the object
print(RunbookRead.to_json())

# convert the object into a dict
runbook_read_dict = runbook_read_instance.to_dict()
# create an instance of RunbookRead from a dict
runbook_read_from_dict = RunbookRead.from_dict(runbook_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


