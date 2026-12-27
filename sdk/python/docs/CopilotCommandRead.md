# CopilotCommandRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by** | **int** |  | [optional] 
**draft** | **object** |  | 
**expires_at** | **datetime** |  | 
**fallback** | **bool** |  | 
**fallback_reason** | **str** |  | [optional] 
**hint** | **str** |  | [optional] 
**id** | **str** |  | 
**kind** | **str** |  | 
**org_id** | **int** |  | 
**prompt** | **str** |  | 
**status** | **str** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.copilot_command_read import CopilotCommandRead

# TODO update the JSON string below
json = "{}"
# create an instance of CopilotCommandRead from a JSON string
copilot_command_read_instance = CopilotCommandRead.from_json(json)
# print the JSON string representation of the object
print(CopilotCommandRead.to_json())

# convert the object into a dict
copilot_command_read_dict = copilot_command_read_instance.to_dict()
# create an instance of CopilotCommandRead from a dict
copilot_command_read_from_dict = CopilotCommandRead.from_dict(copilot_command_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


