# CertificateDigestItem

One expiring/expired certificate in the digest, with a Rust-side `days_until_expiry` (floor division on seconds).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**days_until_expiry** | **int** |  | [optional] 
**expires_at** | **datetime** |  | [optional] 
**hostname** | **str** |  | 
**id** | **int** |  | 
**last_checked_at** | **datetime** |  | [optional] 
**port** | **int** |  | 
**status** | **str** |  | 
**warn_days_before** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.certificate_digest_item import CertificateDigestItem

# TODO update the JSON string below
json = "{}"
# create an instance of CertificateDigestItem from a JSON string
certificate_digest_item_instance = CertificateDigestItem.from_json(json)
# print the JSON string representation of the object
print(CertificateDigestItem.to_json())

# convert the object into a dict
certificate_digest_item_dict = certificate_digest_item_instance.to_dict()
# create an instance of CertificateDigestItem from a dict
certificate_digest_item_from_dict = CertificateDigestItem.from_dict(certificate_digest_item_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


