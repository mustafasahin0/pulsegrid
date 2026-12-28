# DiffPreviewEntry


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**after** | **object** |  | 
**before** | **object** |  | 
**var_field** | **str** |  | 
**kind** | **str** |  | 
**name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.diff_preview_entry import DiffPreviewEntry

# TODO update the JSON string below
json = "{}"
# create an instance of DiffPreviewEntry from a JSON string
diff_preview_entry_instance = DiffPreviewEntry.from_json(json)
# print the JSON string representation of the object
print(DiffPreviewEntry.to_json())

# convert the object into a dict
diff_preview_entry_dict = diff_preview_entry_instance.to_dict()
# create an instance of DiffPreviewEntry from a dict
diff_preview_entry_from_dict = DiffPreviewEntry.from_dict(diff_preview_entry_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


