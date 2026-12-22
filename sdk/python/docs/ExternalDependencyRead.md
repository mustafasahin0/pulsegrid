# ExternalDependencyRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**current_status** | **str** |  | 
**id** | **int** |  | 
**last_checked_at** | **datetime** |  | 
**last_note** | **str** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**provider** | **str** |  | 
**status_url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.external_dependency_read import ExternalDependencyRead

# TODO update the JSON string below
json = "{}"
# create an instance of ExternalDependencyRead from a JSON string
external_dependency_read_instance = ExternalDependencyRead.from_json(json)
# print the JSON string representation of the object
print(ExternalDependencyRead.to_json())

# convert the object into a dict
external_dependency_read_dict = external_dependency_read_instance.to_dict()
# create an instance of ExternalDependencyRead from a dict
external_dependency_read_from_dict = ExternalDependencyRead.from_dict(external_dependency_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


