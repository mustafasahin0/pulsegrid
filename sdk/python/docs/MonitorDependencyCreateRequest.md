# MonitorDependencyCreateRequest

Body of ``POST /monitors/{id}/dependencies``.  Self-dependencies, duplicate edges and edges that would close a cycle are rejected (422 / 409 / 422 — same contract as service dependencies).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**depends_on_monitor_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.monitor_dependency_create_request import MonitorDependencyCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of MonitorDependencyCreateRequest from a JSON string
monitor_dependency_create_request_instance = MonitorDependencyCreateRequest.from_json(json)
# print the JSON string representation of the object
print(MonitorDependencyCreateRequest.to_json())

# convert the object into a dict
monitor_dependency_create_request_dict = monitor_dependency_create_request_instance.to_dict()
# create an instance of MonitorDependencyCreateRequest from a dict
monitor_dependency_create_request_from_dict = MonitorDependencyCreateRequest.from_dict(monitor_dependency_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


