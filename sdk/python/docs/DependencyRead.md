# DependencyRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**current_status** | **str** |  | 
**id** | **int** |  | 
**last_checked_at** | **datetime** |  | [optional] 
**last_note** | **str** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**provider** | **str** |  | 
**status_url** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.dependency_read import DependencyRead

# TODO update the JSON string below
json = "{}"
# create an instance of DependencyRead from a JSON string
dependency_read_instance = DependencyRead.from_json(json)
# print the JSON string representation of the object
print(DependencyRead.to_json())

# convert the object into a dict
dependency_read_dict = dependency_read_instance.to_dict()
# create an instance of DependencyRead from a dict
dependency_read_from_dict = DependencyRead.from_dict(dependency_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


