# SlaPolicyPatchRequest

Partial update — only the targets change; ``severity`` identifies the policy and is not editable (both columns are NOT NULL, so an explicit null is a 422).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ack_target_minutes** | **int** |  | [optional] 
**resolve_target_minutes** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.sla_policy_patch_request import SlaPolicyPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SlaPolicyPatchRequest from a JSON string
sla_policy_patch_request_instance = SlaPolicyPatchRequest.from_json(json)
# print the JSON string representation of the object
print(SlaPolicyPatchRequest.to_json())

# convert the object into a dict
sla_policy_patch_request_dict = sla_policy_patch_request_instance.to_dict()
# create an instance of SlaPolicyPatchRequest from a dict
sla_policy_patch_request_from_dict = SlaPolicyPatchRequest.from_dict(sla_policy_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


