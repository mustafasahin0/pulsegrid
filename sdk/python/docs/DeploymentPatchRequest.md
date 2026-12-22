# DeploymentPatchRequest

Partial update — only the provided fields change.  ``service_id``, ``commit_sha``, ``summary`` and ``deployed_by`` are nullable columns, so an explicit ``null`` clears them. Every other column is NOT NULL, so an explicit ``null`` is rejected.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**commit_sha** | **str** |  | [optional] 
**deployed_at** | **datetime** |  | [optional] 
**deployed_by** | **str** |  | [optional] 
**environment** | **str** |  | [optional] 
**service_id** | **int** |  | [optional] 
**status** | **str** |  | [optional] 
**summary** | **str** |  | [optional] 
**version** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.deployment_patch_request import DeploymentPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of DeploymentPatchRequest from a JSON string
deployment_patch_request_instance = DeploymentPatchRequest.from_json(json)
# print the JSON string representation of the object
print(DeploymentPatchRequest.to_json())

# convert the object into a dict
deployment_patch_request_dict = deployment_patch_request_instance.to_dict()
# create an instance of DeploymentPatchRequest from a dict
deployment_patch_request_from_dict = DeploymentPatchRequest.from_dict(deployment_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


