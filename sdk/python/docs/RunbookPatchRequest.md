# RunbookPatchRequest

Partial update — only the fields present in the payload change.  ``description`` and ``trigger_monitor_id`` can be cleared with null; ``slug`` cannot (NOT NULL). ``steps`` replaces the whole checklist.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auto_attach** | **bool** |  | [optional] 
**description** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**slug** | **str** |  | [optional] 
**steps** | [**List[RunbookStep]**](RunbookStep.md) |  | [optional] 
**trigger_monitor_id** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.runbook_patch_request import RunbookPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of RunbookPatchRequest from a JSON string
runbook_patch_request_instance = RunbookPatchRequest.from_json(json)
# print the JSON string representation of the object
print(RunbookPatchRequest.to_json())

# convert the object into a dict
runbook_patch_request_dict = runbook_patch_request_instance.to_dict()
# create an instance of RunbookPatchRequest from a dict
runbook_patch_request_from_dict = RunbookPatchRequest.from_dict(runbook_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


