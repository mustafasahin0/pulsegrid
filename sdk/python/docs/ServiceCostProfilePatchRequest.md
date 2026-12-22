# ServiceCostProfilePatchRequest

Partial update — only the provided fields change.  An explicit ``null`` for ``service_id`` detaches the profile (it becomes org-wide); every other column is NOT NULL, so nulling it is rejected.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**affected_users_estimate** | **int** |  | [optional] 
**cost_per_minute_usd** | **float** |  | [optional] 
**name** | **str** |  | [optional] 
**service_id** | **int** |  | [optional] 
**sla_penalty_per_hour_usd** | **float** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.service_cost_profile_patch_request import ServiceCostProfilePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ServiceCostProfilePatchRequest from a JSON string
service_cost_profile_patch_request_instance = ServiceCostProfilePatchRequest.from_json(json)
# print the JSON string representation of the object
print(ServiceCostProfilePatchRequest.to_json())

# convert the object into a dict
service_cost_profile_patch_request_dict = service_cost_profile_patch_request_instance.to_dict()
# create an instance of ServiceCostProfilePatchRequest from a dict
service_cost_profile_patch_request_from_dict = ServiceCostProfilePatchRequest.from_dict(service_cost_profile_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


