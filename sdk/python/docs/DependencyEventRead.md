# DependencyEventRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**dependency_id** | **int** |  | 
**id** | **int** |  | 
**new_status** | **str** |  | 
**note** | **str** |  | [optional] 
**previous_status** | **str** |  | 
**recorded_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.dependency_event_read import DependencyEventRead

# TODO update the JSON string below
json = "{}"
# create an instance of DependencyEventRead from a JSON string
dependency_event_read_instance = DependencyEventRead.from_json(json)
# print the JSON string representation of the object
print(DependencyEventRead.to_json())

# convert the object into a dict
dependency_event_read_dict = dependency_event_read_instance.to_dict()
# create an instance of DependencyEventRead from a dict
dependency_event_read_from_dict = DependencyEventRead.from_dict(dependency_event_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


