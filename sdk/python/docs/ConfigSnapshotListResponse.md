# ConfigSnapshotListResponse

Paginated snapshot history — mirrors ``AuditLogListResponse``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**items** | [**List[ConfigSnapshotRead]**](ConfigSnapshotRead.md) |  | 
**limit** | **int** |  | 
**offset** | **int** |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.config_snapshot_list_response import ConfigSnapshotListResponse

# TODO update the JSON string below
json = "{}"
# create an instance of ConfigSnapshotListResponse from a JSON string
config_snapshot_list_response_instance = ConfigSnapshotListResponse.from_json(json)
# print the JSON string representation of the object
print(ConfigSnapshotListResponse.to_json())

# convert the object into a dict
config_snapshot_list_response_dict = config_snapshot_list_response_instance.to_dict()
# create an instance of ConfigSnapshotListResponse from a dict
config_snapshot_list_response_from_dict = ConfigSnapshotListResponse.from_dict(config_snapshot_list_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


