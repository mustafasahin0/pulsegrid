# SilenceRow


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | [optional] 
**ends_at** | **datetime** |  | 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**match_severity** | **str** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**reason** | **str** |  | [optional] 
**starts_at** | **datetime** |  | 
**suppressed_count** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.silence_row import SilenceRow

# TODO update the JSON string below
json = "{}"
# create an instance of SilenceRow from a JSON string
silence_row_instance = SilenceRow.from_json(json)
# print the JSON string representation of the object
print(SilenceRow.to_json())

# convert the object into a dict
silence_row_dict = silence_row_instance.to_dict()
# create an instance of SilenceRow from a dict
silence_row_from_dict = SilenceRow.from_dict(silence_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


