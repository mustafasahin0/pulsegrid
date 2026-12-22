# ExternalDependencySummary

Org-wide counts by current status.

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
from pulsegrid_sdk.models.external_dependency_summary import ExternalDependencySummary

# TODO update the JSON string below
json = "{}"
# create an instance of ExternalDependencySummary from a JSON string
external_dependency_summary_instance = ExternalDependencySummary.from_json(json)
# print the JSON string representation of the object
print(ExternalDependencySummary.to_json())

# convert the object into a dict
external_dependency_summary_dict = external_dependency_summary_instance.to_dict()
# create an instance of ExternalDependencySummary from a dict
external_dependency_summary_from_dict = ExternalDependencySummary.from_dict(external_dependency_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


