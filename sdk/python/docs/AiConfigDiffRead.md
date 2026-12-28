# AiConfigDiffRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**changes** | **object** |  | 
**created_at** | **datetime** |  | 
**created_by** | **int** |  | [optional] 
**expires_at** | **datetime** |  | 
**fallback** | **bool** |  | 
**fallback_reason** | **str** |  | [optional] 
**hint** | **str** |  | [optional] 
**id** | **int** |  | 
**org_id** | **int** |  | 
**preview** | [**List[DiffPreviewEntry]**](DiffPreviewEntry.md) |  | 
**prompt** | **str** |  | 
**status** | **str** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.ai_config_diff_read import AiConfigDiffRead

# TODO update the JSON string below
json = "{}"
# create an instance of AiConfigDiffRead from a JSON string
ai_config_diff_read_instance = AiConfigDiffRead.from_json(json)
# print the JSON string representation of the object
print(AiConfigDiffRead.to_json())

# convert the object into a dict
ai_config_diff_read_dict = ai_config_diff_read_instance.to_dict()
# create an instance of AiConfigDiffRead from a dict
ai_config_diff_read_from_dict = AiConfigDiffRead.from_dict(ai_config_diff_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


