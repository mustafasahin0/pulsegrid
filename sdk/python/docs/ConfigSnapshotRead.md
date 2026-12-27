# ConfigSnapshotRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | [optional] 
**format** | **str** |  | 
**id** | **int** |  | 
**monitors_count** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**payload_json** | **str** |  | 
**slos_count** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.config_snapshot_read import ConfigSnapshotRead

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigSnapshotRead from a JSON string
config_snapshot_read_instance = ConfigSnapshotRead.from_json(json)
# print the JSON string representation of the object
print(ConfigSnapshotRead.to_json())

# convert the object into a dict
config_snapshot_read_dict = config_snapshot_read_instance.to_dict()
# create an instance of ConfigSnapshotRead from a dict
config_snapshot_read_from_dict = ConfigSnapshotRead.from_dict(config_snapshot_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


