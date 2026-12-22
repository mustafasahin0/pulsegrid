# RunbookCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auto_attach** | **bool** |  | [optional] [default to False]
**description** | **str** |  | [optional] 
**name** | **str** |  | 
**slug** | **str** |  | [optional] 
**steps** | [**List[RunbookStep]**](RunbookStep.md) |  | [optional] 
**trigger_monitor_id** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.runbook_create_request import RunbookCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of RunbookCreateRequest from a JSON string
runbook_create_request_instance = RunbookCreateRequest.from_json(json)
# print the JSON string representation of the object
print(RunbookCreateRequest.to_json())

# convert the object into a dict
runbook_create_request_dict = runbook_create_request_instance.to_dict()
# create an instance of RunbookCreateRequest from a dict
runbook_create_request_from_dict = RunbookCreateRequest.from_dict(runbook_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


