# MonitorDependencySuggestion


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**depends_on_monitor_id** | **int** |  | 
**depends_on_monitor_name** | **str** |  | 
**monitor_id** | **int** |  | 
**monitor_name** | **str** |  | 
**shared_value** | **str** | The shared host, or the shared service&#39;s name. | 
**signal** | **str** | &#x60;\&quot;shared_host\&quot;&#x60; | &#x60;\&quot;shared_service\&quot;&#x60; — the only signals ever emitted. No check-result correlation: co-failure proves a shared cause, not a dependency, and false edges suppress real incidents. | 

## Example

```python
from pulsegrid_sdk.models.monitor_dependency_suggestion import MonitorDependencySuggestion

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorDependencySuggestion from a JSON string
monitor_dependency_suggestion_instance = MonitorDependencySuggestion.from_json(json)
# print the JSON string representation of the object
print(MonitorDependencySuggestion.to_json())

# convert the object into a dict
monitor_dependency_suggestion_dict = monitor_dependency_suggestion_instance.to_dict()
# create an instance of MonitorDependencySuggestion from a dict
monitor_dependency_suggestion_from_dict = MonitorDependencySuggestion.from_dict(monitor_dependency_suggestion_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


