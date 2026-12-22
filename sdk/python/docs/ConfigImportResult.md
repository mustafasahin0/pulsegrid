# ConfigImportResult

POST /config/import response (preview or apply).  ``snapshot_id`` is set only on a real apply — dry runs write nothing, not even a snapshot row.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**dry_run** | **bool** |  | 
**items** | [**List[ConfigImportItem]**](ConfigImportItem.md) |  | 
**monitors_created** | **int** |  | 
**monitors_updated** | **int** |  | 
**slos_created** | **int** |  | 
**slos_updated** | **int** |  | 
**snapshot_id** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.config_import_result import ConfigImportResult

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigImportResult from a JSON string
config_import_result_instance = ConfigImportResult.from_json(json)
# print the JSON string representation of the object
print(ConfigImportResult.to_json())

# convert the object into a dict
config_import_result_dict = config_import_result_instance.to_dict()
# create an instance of ConfigImportResult from a dict
config_import_result_from_dict = ConfigImportResult.from_dict(config_import_result_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


