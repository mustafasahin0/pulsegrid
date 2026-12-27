# CopilotConfirmResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**kind** | **str** |  | 
**monitor** | [**MonitorRead**](MonitorRead.md) |  | [optional] 
**query** | **str** |  | [optional] 
**route** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.copilot_confirm_response import CopilotConfirmResponse

# TODO update the JSON string below
json = "{}"
# create an instance of CopilotConfirmResponse from a JSON string
copilot_confirm_response_instance = CopilotConfirmResponse.from_json(json)
# print the JSON string representation of the object
print(CopilotConfirmResponse.to_json())

# convert the object into a dict
copilot_confirm_response_dict = copilot_confirm_response_instance.to_dict()
# create an instance of CopilotConfirmResponse from a dict
copilot_confirm_response_from_dict = CopilotConfirmResponse.from_dict(copilot_confirm_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


