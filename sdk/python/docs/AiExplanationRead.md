# AiExplanationRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**evidence** | **object** |  | 
**explanation** | **str** |  | 
**fallback** | **bool** |  | 
**kind** | **str** |  | 
**risk** | **str** |  | [optional] 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.ai_explanation_read import AiExplanationRead

# TODO update the JSON string below
json = "{}"
# create an instance of AiExplanationRead from a JSON string
ai_explanation_read_instance = AiExplanationRead.from_json(json)
# print the JSON string representation of the object
print(AiExplanationRead.to_json())

# convert the object into a dict
ai_explanation_read_dict = ai_explanation_read_instance.to_dict()
# create an instance of AiExplanationRead from a dict
ai_explanation_read_from_dict = AiExplanationRead.from_dict(ai_explanation_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


