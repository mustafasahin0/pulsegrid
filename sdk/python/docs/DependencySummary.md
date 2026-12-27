# DependencySummary


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**degraded** | **int** |  | 
**maintenance** | **int** |  | 
**operational** | **int** |  | 
**outage** | **int** |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.dependency_summary import DependencySummary

# TODO update the JSON string below
json = "{}"
# create an instance of DependencySummary from a JSON string
dependency_summary_instance = DependencySummary.from_json(json)
# print the JSON string representation of the object
print(DependencySummary.to_json())

# convert the object into a dict
dependency_summary_dict = dependency_summary_instance.to_dict()
# create an instance of DependencySummary from a dict
dependency_summary_from_dict = DependencySummary.from_dict(dependency_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


