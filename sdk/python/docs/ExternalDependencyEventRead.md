# ExternalDependencyEventRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**dependency_id** | **int** |  | 
**id** | **int** |  | 
**new_status** | **str** |  | 
**note** | **str** |  | 
**previous_status** | **str** |  | 
**recorded_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.external_dependency_event_read import ExternalDependencyEventRead

# TODO update the JSON string below
json = "{}"
# create an instance of ExternalDependencyEventRead from a JSON string
external_dependency_event_read_instance = ExternalDependencyEventRead.from_json(json)
# print the JSON string representation of the object
print(ExternalDependencyEventRead.to_json())

# convert the object into a dict
external_dependency_event_read_dict = external_dependency_event_read_instance.to_dict()
# create an instance of ExternalDependencyEventRead from a dict
external_dependency_event_read_from_dict = ExternalDependencyEventRead.from_dict(external_dependency_event_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


