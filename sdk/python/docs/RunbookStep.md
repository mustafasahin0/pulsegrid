# RunbookStep

One checklist step stored in ``runbooks.steps_json``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.runbook_step import RunbookStep

# TODO update the JSON string below
json = "{}"
# create an instance of RunbookStep from a JSON string
runbook_step_instance = RunbookStep.from_json(json)
# print the JSON string representation of the object
print(RunbookStep.to_json())

# convert the object into a dict
runbook_step_dict = runbook_step_instance.to_dict()
# create an instance of RunbookStep from a dict
runbook_step_from_dict = RunbookStep.from_dict(runbook_step_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


