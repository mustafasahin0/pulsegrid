# AiByokStatus


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**byok_set** | **bool** | Whether the key was just set by this request. | 
**has_byok_key** | **bool** |  | 

## Example

```python
from pulsegrid_sdk.models.ai_byok_status import AiByokStatus

# TODO update the JSON string below
json = "{}"
# create an instance of AiByokStatus from a JSON string
ai_byok_status_instance = AiByokStatus.from_json(json)
# print the JSON string representation of the object
print(AiByokStatus.to_json())

# convert the object into a dict
ai_byok_status_dict = ai_byok_status_instance.to_dict()
# create an instance of AiByokStatus from a dict
ai_byok_status_from_dict = AiByokStatus.from_dict(ai_byok_status_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


