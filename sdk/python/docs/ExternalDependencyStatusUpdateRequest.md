# ExternalDependencyStatusUpdateRequest

Status change body — the transition is recorded in the event history and ``last_checked_at`` is stamped to now.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**note** | **str** |  | [optional] 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.external_dependency_status_update_request import ExternalDependencyStatusUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ExternalDependencyStatusUpdateRequest from a JSON string
external_dependency_status_update_request_instance = ExternalDependencyStatusUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(ExternalDependencyStatusUpdateRequest.to_json())

# convert the object into a dict
external_dependency_status_update_request_dict = external_dependency_status_update_request_instance.to_dict()
# create an instance of ExternalDependencyStatusUpdateRequest from a dict
external_dependency_status_update_request_from_dict = ExternalDependencyStatusUpdateRequest.from_dict(external_dependency_status_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


