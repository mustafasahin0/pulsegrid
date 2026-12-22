# ConfigImportItem

Per-item outcome of an import — one per payload monitor/SLO, in order.  ``error`` items are skipped (they never block the rest of the payload); ``detail`` explains why.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action** | **str** |  | 
**detail** | **str** |  | [optional] 
**kind** | **str** |  | 
**name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.config_import_item import ConfigImportItem

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigImportItem from a JSON string
config_import_item_instance = ConfigImportItem.from_json(json)
# print the JSON string representation of the object
print(ConfigImportItem.to_json())

# convert the object into a dict
config_import_item_dict = config_import_item_instance.to_dict()
# create an instance of ConfigImportItem from a dict
config_import_item_from_dict = ConfigImportItem.from_dict(config_import_item_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


