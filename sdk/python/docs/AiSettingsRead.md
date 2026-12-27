# AiSettingsRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ai_first_ui** | **bool** |  | 
**ai_first_ui_global** | **bool** | Global operator kill switch (&#x60;AI_FIRST_UI_ENABLED&#x60;). | 
**autonomy** | **str** |  | 
**base_url** | **str** |  | [optional] 
**configured** | **bool** | Whether any LLM credential exists for this org: platform key (&#x60;AGENT_LLM_*&#x60;) or a stored BYOK key. | 
**created_at** | **datetime** |  | [optional] 
**enabled** | **bool** |  | 
**has_byok_key** | **bool** |  | 
**model** | **str** |  | 
**org_id** | **int** |  | 
**platform_configured** | **bool** |  | 
**updated_at** | **datetime** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.ai_settings_read import AiSettingsRead

# TODO update the JSON string below
json = "{}"
# create an instance of AiSettingsRead from a JSON string
ai_settings_read_instance = AiSettingsRead.from_json(json)
# print the JSON string representation of the object
print(AiSettingsRead.to_json())

# convert the object into a dict
ai_settings_read_dict = ai_settings_read_instance.to_dict()
# create an instance of AiSettingsRead from a dict
ai_settings_read_from_dict = AiSettingsRead.from_dict(ai_settings_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


