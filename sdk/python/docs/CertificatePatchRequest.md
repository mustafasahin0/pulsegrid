# CertificatePatchRequest

Partial update — only the provided fields change.  All patchable columns are NOT NULL (the snapshot/status columns are owned by ``record-check``), so an explicit ``null`` is rejected.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**hostname** | **str** |  | [optional] 
**port** | **int** |  | [optional] 
**warn_days_before** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.certificate_patch_request import CertificatePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of CertificatePatchRequest from a JSON string
certificate_patch_request_instance = CertificatePatchRequest.from_json(json)
# print the JSON string representation of the object
print(CertificatePatchRequest.to_json())

# convert the object into a dict
certificate_patch_request_dict = certificate_patch_request_instance.to_dict()
# create an instance of CertificatePatchRequest from a dict
certificate_patch_request_from_dict = CertificatePatchRequest.from_dict(certificate_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


